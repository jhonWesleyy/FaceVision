"""Router de análise de expressões faciais."""

from __future__ import annotations

import cv2
import face_recognition
import numpy as np
from fastapi import APIRouter, HTTPException
from numpy.typing import NDArray

from models.schemas import BoundingBox, ExpressionResult, ExpressionsResponse, ImagePayload
from services.face_service import ImageBGR, decode_image, encode_image

router = APIRouter()

# ── DeepFace opcional ─────────────────────────────────────────────────────────
try:
    from deepface import DeepFace as _DeepFace  # type: ignore[import-untyped]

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


def _analyze_deepface(img: ImageBGR) -> list[ExpressionResult]:
    """Analisa expressões usando DeepFace (VGG-Face / ArcFace).

    Args:
        img: Imagem BGR de entrada.

    Returns:
        Lista de ExpressionResult com scores normalizados.
    """
    results: list[ExpressionResult] = []

    try:
        analysis: list[dict[str, object]] = _DeepFace.analyze(  # type: ignore[misc]
            img, actions=["emotion"], enforce_detection=False, silent=True
        )
        if not isinstance(analysis, list):
            analysis = [analysis]  # type: ignore[list-item]

        for face_data in analysis:
            raw_emotions: dict[str, float] = face_data.get("emotion", {})  # type: ignore[assignment]
            scores_pt = {
                _LABELS_PT.get(k, k): round(v / 100.0, 3)
                for k, v in raw_emotions.items()
            }
            dominant_en: str = str(face_data.get("dominant_emotion", "neutral"))
            dominant = _LABELS_PT.get(dominant_en, "Neutro")
            confidence = scores_pt.get(dominant, 0.0)

            region: dict[str, int] = face_data.get("region", {})  # type: ignore[assignment]
            box = BoundingBox(
                top=region.get("y", 0),
                left=region.get("x", 0),
                bottom=region.get("y", 0) + region.get("h", 0),
                right=region.get("x", 0) + region.get("w", 0),
            )

            results.append(
                ExpressionResult(
                    expression=dominant,
                    scores=scores_pt,
                    confidence=confidence,
                    method="deepface",
                    face_box=box,
                )
            )
    except Exception:  # noqa: BLE001
        pass

    return results


def _analyze_heuristic(img: ImageBGR) -> list[ExpressionResult]:
    """Fallback heurístico via OpenCV quando DeepFace não está disponível.

    Usa média e desvio padrão de intensidade como proxy de expressão.

    Args:
        img: Imagem BGR de entrada.

    Returns:
        Lista de ExpressionResult com scores aproximados.
    """
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    gray: NDArray[np.uint8] = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    locations: list[tuple[int, int, int, int]] = face_recognition.face_locations(rgb)  # type: ignore[assignment]
    results: list[ExpressionResult] = []

    for top, right, bottom, left in locations:
        roi: NDArray[np.uint8] = gray[top:bottom, left:right]
        mean_val = float(np.mean(roi))
        std_val = float(np.std(roi))

        if std_val > 60:
            dominant, scores = "Surpresa", {"Surpresa": 0.6, "Feliz": 0.2, "Neutro": 0.2}
        elif mean_val > 140:
            dominant, scores = "Feliz", {"Feliz": 0.5, "Neutro": 0.3, "Surpresa": 0.2}
        else:
            dominant, scores = "Neutro", {"Neutro": 0.6, "Triste": 0.2, "Feliz": 0.2}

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


def _annotate(img: ImageBGR, results: list[ExpressionResult]) -> ImageBGR:
    """Desenha expressões detectadas na imagem.

    Args:
        img: Imagem BGR original.
        results: Lista de expressões detectadas.

    Returns:
        Nova imagem BGR com anotações.
    """
    annotated: ImageBGR = img.copy()

    for face in results:
        b = face.face_box
        color = _COLORS.get(face.expression, (200, 200, 200))

        cv2.rectangle(annotated, (b.left, b.top), (b.right, b.bottom), color, 2)
        cv2.rectangle(annotated, (b.left, b.bottom - 34), (b.right, b.bottom), color, cv2.FILLED)

        label = f"{face.expression} {face.confidence:.0%}"
        cv2.putText(
            annotated, label, (b.left + 4, b.bottom - 10),
            cv2.FONT_HERSHEY_DUPLEX, 0.55, (255, 255, 255), 1,
        )

    return annotated


@router.post("/analyze", response_model=ExpressionsResponse, summary="Analisar expressões faciais")
def analyze_expressions(payload: ImagePayload) -> ExpressionsResponse:
    """Classifica expressões faciais em 7 categorias (Feliz, Triste, Raiva, etc.).

    Usa DeepFace quando disponível; fallback heurístico via OpenCV caso contrário.
    Instale ``deepface`` e ``tf-keras`` para maior precisão.
    """
    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    if DEEPFACE_AVAILABLE:
        faces = _analyze_deepface(img)
        method_used = "DeepFace (deep learning)"
    else:
        faces = _analyze_heuristic(img)
        method_used = "Heurística OpenCV (instale deepface para maior precisão)"

    annotated = _annotate(img, faces)

    return ExpressionsResponse(
        faces=faces,
        annotated_image=encode_image(annotated),
        method_used=method_used,
    )
