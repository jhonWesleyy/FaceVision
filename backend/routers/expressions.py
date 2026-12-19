"""Router de análise de expressões faciais."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import face_recognition
import numpy as np
from fastapi import APIRouter, Depends, HTTPException

from models.schemas import BoundingBox, ExpressionResult, ExpressionsResponse, ImagePayload
from routers import tracking
from services.face_service import ImageBGR, decode_image, draw_label, encode_image
from services.limits import limit_image_concurrency

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from routers.tracking import _Predictor, _Rect

logger = logging.getLogger(__name__)

router = APIRouter()

_METHOD_DEEPFACE = "DeepFace (deep learning)"
_METHOD_HEURISTIC = "Heurística OpenCV (instale deepface para maior precisão)"
_METHOD_FALLBACK = "Heurística OpenCV (DeepFace falhou nesta imagem)"
_ANALYSIS_FAILED = "Não foi possível analisar as expressões desta imagem."


class DeepFaceResultError(Exception):
    """Resposta do DeepFace com formato inesperado (tratada como erro do modelo)."""


# ── DeepFace opcional ─────────────────────────────────────────────────────────
try:
    from deepface import DeepFace as _DeepFace

    DEEPFACE_AVAILABLE = True
except ImportError:
    DEEPFACE_AVAILABLE = False

# Mapeamento de rótulos em inglês para português
_LABELS_PT: dict[str, str] = {
    "angry": "Raiva",
    "disgust": "Nojo",
    "fear": "Medo",
    "happy": "Feliz",
    "sad": "Triste",
    "surprise": "Surpresa",
    "neutral": "Neutro",
}

# Cores BGR por expressão
_COLORS: dict[str, tuple[int, int, int]] = {
    "Feliz": (0, 220, 100),
    "Triste": (200, 100, 0),
    "Raiva": (0, 0, 220),
    "Surpresa": (0, 200, 220),
    "Medo": (100, 0, 200),
    "Nojo": (0, 150, 50),
    "Neutro": (160, 160, 160),
}


def _as_str_dict(value: object, field: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise DeepFaceResultError(f"campo '{field}' ausente ou inválido")
    return value


def _region_int(region: dict[str, object], key: str) -> int:
    value = region.get(key, 0)
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise DeepFaceResultError(f"região '{key}' inválida")
    return int(value)


def _parse_deepface_face(face_data: object) -> ExpressionResult | None:
    """Converte uma entrada do DeepFace; None quando não há rosto de fato.

    Com ``enforce_detection=False`` o DeepFace devolve a imagem inteira com
    ``face_confidence`` 0 quando o detector não acha rosto: isso é "sem rosto", não erro.
    """
    data = _as_str_dict(face_data, "face")

    face_confidence = data.get("face_confidence")
    if isinstance(face_confidence, int | float) and face_confidence <= 0:
        return None

    raw_emotions = _as_str_dict(data.get("emotion"), "emotion")
    scores_pt: dict[str, float] = {}
    for key, value in raw_emotions.items():
        if not isinstance(value, int | float) or isinstance(value, bool):
            raise DeepFaceResultError("score de emoção inválido")
        scores_pt[_LABELS_PT.get(key, key)] = min(max(round(float(value) / 100.0, 3), 0.0), 1.0)

    dominant = _LABELS_PT.get(str(data.get("dominant_emotion", "neutral")), "Neutro")
    region = _as_str_dict(data.get("region", {}), "region")
    x, y = _region_int(region, "x"), _region_int(region, "y")
    w, h = _region_int(region, "w"), _region_int(region, "h")

    return ExpressionResult(
        expression=dominant,
        scores=scores_pt,
        confidence=scores_pt.get(dominant, 0.0),
        method="deepface",
        face_box=BoundingBox(top=y, left=x, bottom=y + h, right=x + w),
    )


def _analyze_deepface(img: ImageBGR) -> list[ExpressionResult]:
    """Analisa expressões usando DeepFace.

    Não captura exceções: quem chama decide entre fallback e erro HTTP.

    Args:
        img: Imagem BGR de entrada.

    Returns:
        Lista de ExpressionResult (vazia se não houver rosto).

    Raises:
        DeepFaceResultError: resposta em formato inesperado.
        Exception: qualquer erro do próprio DeepFace/TensorFlow.
    """
    analysis: object = _DeepFace.analyze(
        img, actions=["emotion"], enforce_detection=False, silent=True
    )
    entries = analysis if isinstance(analysis, list) else [analysis]

    results: list[ExpressionResult] = []
    for face_data in entries:
        parsed = _parse_deepface_face(face_data)
        if parsed is not None:
            results.append(parsed)
    return results


# ── Heurística por landmarks (68 pontos do dlib) ─────────────────────────────
# Medidas normalizadas pela distância entre os cantos externos dos olhos (36 e 45), para não
# depender da distância até a câmera; e geométricas, para não depender da iluminação.
# Limiares iniciais estimados a partir de proporções faciais típicas (não calibrados).
_SMILE_MIN_LIFT = 0.03  # cantos da boca acima do centro dos lábios
_SMILE_MIN_WIDTH = 0.60  # largura da boca com cantos levantados
_SMILE_WIDE_WIDTH = 0.70  # boca larga o bastante para contar como sorriso sozinha
_SURPRISE_MIN_OPEN = 0.35  # abertura interna dos lábios / largura da boca
_SURPRISE_MIN_BROW = 0.28  # sobrancelhas acima da pálpebra superior

_SCORES: dict[str, dict[str, float]] = {
    "Feliz": {"Feliz": 0.5, "Neutro": 0.3, "Surpresa": 0.2},
    "Surpresa": {"Surpresa": 0.6, "Feliz": 0.2, "Neutro": 0.2},
    "Neutro": {"Neutro": 0.6, "Triste": 0.2, "Feliz": 0.2},
}


@dataclass(frozen=True)
class MouthBrowMetrics:
    """Medidas geométricas de um rosto, em unidades da distância entre os olhos."""

    mouth_width: float
    corner_lift: float
    mouth_open: float
    brow_raise: float


def _dist(a: NDArray[np.float64], b: NDArray[np.float64]) -> float:
    return float(np.linalg.norm(a - b))


def landmark_metrics(points: NDArray[np.float64]) -> MouthBrowMetrics | None:
    """Calcula as medidas a partir dos 68 pontos (x, y); None se o rosto for degenerado."""
    eye_span = _dist(points[36], points[45])
    mouth_span = _dist(points[48], points[54])
    if eye_span < 1.0 or mouth_span < 1.0:
        return None

    # Y cresce para baixo: positivo = cantos acima do centro dos lábios internos.
    lips_center_y = (points[62, 1] + points[66, 1]) / 2.0
    corners_y = (points[48, 1] + points[54, 1]) / 2.0

    # Sobrancelha direita (17-21) sobre a pálpebra 37-38; esquerda (22-26) sobre 43-44.
    brow_y = (np.mean(points[17:22, 1]) + np.mean(points[22:27, 1])) / 2.0
    lid_y = (np.mean(points[37:39, 1]) + np.mean(points[43:45, 1])) / 2.0

    return MouthBrowMetrics(
        mouth_width=mouth_span / eye_span,
        corner_lift=float(lips_center_y - corners_y) / eye_span,
        mouth_open=_dist(points[62], points[66]) / mouth_span,
        brow_raise=float(lid_y - brow_y) / eye_span,
    )


def classify_metrics(m: MouthBrowMetrics) -> str:
    """Feliz, Surpresa ou Neutro. Sorriso tem prioridade (gargalhada também abre a boca)."""
    smiling = (
        m.corner_lift >= _SMILE_MIN_LIFT and m.mouth_width >= _SMILE_MIN_WIDTH
    ) or m.mouth_width >= _SMILE_WIDE_WIDTH
    if smiling:
        return "Feliz"
    if m.mouth_open >= _SURPRISE_MIN_OPEN and m.brow_raise >= _SURPRISE_MIN_BROW:
        return "Surpresa"
    return "Neutro"


def _dlib_rect(top: int, right: int, bottom: int, left: int) -> _Rect:
    import dlib  # só chamado com o preditor carregado, logo o dlib existe

    rect: _Rect = dlib.rectangle(left, top, right, bottom)
    return rect


def _landmark_expression(
    predictor: _Predictor, gray: NDArray[np.uint8], box: tuple[int, int, int, int]
) -> str | None:
    top, right, bottom, left = box
    shape = predictor(gray, _dlib_rect(top, right, bottom, left))
    points = np.array([(shape.part(i).x, shape.part(i).y) for i in range(68)], np.float64)
    metrics = landmark_metrics(points)
    return None if metrics is None else classify_metrics(metrics)


def _brightness_expression(gray: NDArray[np.uint8], box: tuple[int, int, int, int]) -> str:
    """Último recurso sem landmarks: brilho da região (fraco, depende da iluminação)."""
    top, right, bottom, left = box
    roi: NDArray[np.uint8] = gray[top:bottom, left:right]
    if float(np.std(roi)) > 60:
        return "Surpresa"
    if float(np.mean(roi)) > 140:
        return "Feliz"
    return "Neutro"


def _analyze_heuristic(img: ImageBGR) -> list[ExpressionResult]:
    """Fallback heurístico quando o DeepFace não está disponível ou falha.

    Com o modelo de 68 landmarks do dlib (o mesmo do rastreamento), classifica pela
    geometria da boca e das sobrancelhas; sem ele, usa o brilho da região do rosto.

    Args:
        img: Imagem BGR de entrada.

    Returns:
        Lista de ExpressionResult com scores aproximados (fixos por classe).
    """
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    gray = np.asarray(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), dtype=np.uint8)
    predictor = tracking._LANDMARKS.predictor  # lido a cada chamada (os testes trocam)

    locations: list[tuple[int, int, int, int]] = face_recognition.face_locations(rgb)
    results: list[ExpressionResult] = []

    for top, right, bottom, left in locations:
        box = (top, right, bottom, left)
        dominant = _landmark_expression(predictor, gray, box) if predictor else None
        if dominant is None:
            dominant = _brightness_expression(gray, box)
        scores = dict(_SCORES[dominant])

        results.append(
            ExpressionResult(
                expression=dominant,
                scores=scores,
                confidence=scores[dominant],
                method="heuristic",
                face_box=BoundingBox(top=top, right=right, bottom=bottom, left=left),
            )
        )

    return results


def _run_heuristic(img: ImageBGR) -> list[ExpressionResult]:
    """Executa a heurística; se ela também falhar, responde 500 com mensagem segura."""
    try:
        return _analyze_heuristic(img)
    except Exception as exc:  # sem fallback utilizável: erro HTTP controlado
        logger.error("Heurística de expressões falhou (%s).", type(exc).__name__)
        raise HTTPException(status_code=500, detail=_ANALYSIS_FAILED) from exc


def _annotate(
    img: ImageBGR, results: list[ExpressionResult], *, mirrored: bool = False
) -> ImageBGR:
    """Desenha expressões detectadas na imagem.

    Args:
        img: Imagem BGR original.
        results: Lista de expressões detectadas.
        mirrored: Rótulos invertidos para exibição espelhada (ver ``draw_label``).

    Returns:
        Nova imagem BGR com anotações.
    """
    annotated: ImageBGR = img.copy()

    for face in results:
        b = face.face_box
        color = _COLORS.get(face.expression, (200, 200, 200))

        cv2.rectangle(annotated, (b.left, b.top), (b.right, b.bottom), color, 2)
        cv2.rectangle(annotated, (b.left, b.bottom - 34), (b.right, b.bottom), color, cv2.FILLED)

        # Nunca em "%": sugeriria uma probabilidade. Na heurística os valores são fixos (só o
        # selo de estimativa); no DeepFace o score do modelo vai em decimal.
        if face.method == "heuristic":
            label = f"{face.expression} (estimativa)"
        else:
            label = f"{face.expression} (score {face.confidence:.2f})"
        draw_label(
            annotated, label, (b.left + 4, b.bottom - 10), 0.55, (255, 255, 255), mirrored=mirrored
        )

    return annotated


@router.post(
    "/analyze",
    response_model=ExpressionsResponse,
    summary="Analisar expressões faciais",
    dependencies=[Depends(limit_image_concurrency)],
)
def analyze_expressions(payload: ImagePayload) -> ExpressionsResponse:
    """Classifica expressões faciais em 7 categorias (Feliz, Triste, Raiva, etc.).

    Usa DeepFace quando disponível. Se ele não estiver instalado ou falhar nesta imagem,
    aplica a heurística via OpenCV e diz isso em ``method_used`` e em ``method`` de cada
    rosto. Sem fallback utilizável, responde 500. Instale ``deepface`` e ``tf-keras``
    para maior precisão.
    """
    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    if DEEPFACE_AVAILABLE:
        try:
            faces = _analyze_deepface(img)
            method_used = _METHOD_DEEPFACE
        except Exception as exc:  # DeepFace/TensorFlow lançam tipos variados
            # Só o tipo: a mensagem pode carregar detalhes da entrada.
            logger.warning(
                "DeepFace falhou (%s); usando heurística como fallback.", type(exc).__name__
            )
            faces = _run_heuristic(img)
            method_used = _METHOD_FALLBACK
    else:
        faces = _run_heuristic(img)
        method_used = _METHOD_HEURISTIC

    annotated = _annotate(img, faces, mirrored=payload.mirrored)

    return ExpressionsResponse(
        faces=faces,
        annotated_image=encode_image(annotated),
        method_used=method_used,
    )
