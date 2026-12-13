"""Router de rastreamento facial — landmarks 68 pontos e estimativa de pose."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import cv2
import face_recognition
import numpy as np
from fastapi import APIRouter, Depends, HTTPException

from models.schemas import (
    BoundingBox,
    HeadPose,
    ImagePayload,
    LandmarkPoint,
    TrackedFace,
    TrackingResult,
)
from services.face_service import ImageBGR, decode_image, draw_label, encode_image
from services.limits import limit_image_concurrency

if TYPE_CHECKING:
    from collections.abc import Iterable

    from numpy.typing import NDArray

logger = logging.getLogger(__name__)

router = APIRouter()

# ── dlib opcional ─────────────────────────────────────────────────────────────
_PREDICTOR_FILENAME = "shape_predictor_68_face_landmarks.dat"
_PREDICTOR_PATH = os.path.join(os.path.dirname(__file__), "..", "models", _PREDICTOR_FILENAME)

# Mensagens devolvidas em TrackingResult.landmarks_status (sem caminhos locais)
STATUS_DLIB_MISSING = (
    "Biblioteca dlib não instalada no servidor: usando detecção simples, sem landmarks."
)
STATUS_MODEL_MISSING = (
    "Modelo de landmarks ausente no servidor (rode `make models` no backend): "
    "usando detecção simples, sem landmarks."
)
STATUS_MODEL_FAILED = (
    "Falha ao carregar o modelo de landmarks (arquivo corrompido ou incompatível): "
    "usando detecção simples, sem landmarks."
)


class _Point(Protocol):
    @property
    def x(self) -> int: ...
    @property
    def y(self) -> int: ...


class _Shape(Protocol):
    def part(self, index: int, /) -> _Point: ...


class _Rect(Protocol):
    def left(self) -> int: ...
    def top(self) -> int: ...
    def right(self) -> int: ...
    def bottom(self) -> int: ...


class _Detector(Protocol):
    def __call__(self, image: NDArray[np.uint8], upsample: int, /) -> Iterable[_Rect]: ...


class _Predictor(Protocol):
    def __call__(self, image: NDArray[np.uint8], rect: _Rect, /) -> _Shape: ...


@dataclass(frozen=True)
class LandmarksState:
    """Resultado da inicialização do dlib. ``status`` é None quando tudo carregou."""

    detector: _Detector | None
    predictor: _Predictor | None
    status: str | None

    @property
    def available(self) -> bool:
        return self.detector is not None and self.predictor is not None


def load_landmarks(path: str) -> LandmarksState:
    """Carrega detector e preditor do dlib, registrando no log por que falhou.

    Distingue três falhas: dlib não instalado, arquivo do modelo ausente e erro ao
    carregar o modelo. Os logs citam só o nome do arquivo e o tipo da exceção, nunca o
    caminho absoluto (a mensagem do dlib costuma trazê-lo). Em qualquer falha, a rota
    usa o fallback com ``face_recognition``.
    """
    try:
        import dlib
    except ImportError:
        logger.warning("dlib não está instalado; landmarks desativados (usando fallback).")
        return LandmarksState(None, None, STATUS_DLIB_MISSING)

    if not os.path.isfile(path):
        logger.warning(
            "Modelo de landmarks %s ausente; rode `make models`. Usando fallback.",
            _PREDICTOR_FILENAME,
        )
        return LandmarksState(None, None, STATUS_MODEL_MISSING)

    try:
        detector: _Detector = dlib.get_frontal_face_detector()
        predictor: _Predictor = dlib.shape_predictor(path)
    except Exception as exc:  # o dlib lança RuntimeError e outros tipos
        logger.warning(
            "Falha ao carregar o modelo de landmarks %s (%s); usando fallback.",
            _PREDICTOR_FILENAME,
            type(exc).__name__,
        )
        return LandmarksState(None, None, STATUS_MODEL_FAILED)

    return LandmarksState(detector, predictor, None)


# Carregado uma vez no import; lido a cada requisição (os testes podem trocar).
_LANDMARKS = load_landmarks(_PREDICTOR_PATH)

# Modelo facial canônico (unidades arbitrárias) na convenção em que foi publicado:
# Y para CIMA e Z saindo do rosto em direção à câmera. "Direito/esquerdo" é o da pessoa
# filmada; com a imagem não espelhada, o lado direito dela aparece à esquerda (X < 0).
_MODEL_POINTS_FACE_UP: NDArray[np.float64] = np.array(
    [
        (0.0, 0.0, 0.0),  # Ponta do nariz (30)
        (0.0, -330.0, -65.0),  # Queixo (8)
        (-225.0, 170.0, -135.0),  # Canto externo do olho direito da pessoa (36)
        (225.0, 170.0, -135.0),  # Canto externo do olho esquerdo da pessoa (45)
        (-150.0, -150.0, -125.0),  # Canto da boca, lado direito da pessoa (48)
        (150.0, -150.0, -125.0),  # Canto da boca, lado esquerdo da pessoa (54)
    ],
    dtype=np.float64,
)

# A câmera do OpenCV usa X para a direita da imagem, Y para BAIXO e Z para a FRENTE (para
# longe da lente). Usar o modelo acima direto faz o solvePnP achar um rosto de cabeça para
# baixo (pitch perto de ±180° com o rosto frontal). diag(1, -1, -1) é uma rotação de 180° em
# torno de X (determinante +1, não espelha o rosto) que leva o modelo para a convenção da
# câmera: queixo abaixo do nariz (Y > 0) e mais longe da lente (Z > 0). Com isso, rosto
# frontal ⇒ rotação identidade.
_MODEL_POINTS_3D: NDArray[np.float64] = _MODEL_POINTS_FACE_UP * np.array([1.0, -1.0, -1.0])

# Abaixo deste ângulo (em pitch e em yaw) a pose é "Frente"
_POSE_THRESHOLD_DEG = 15.0


# Índices dos landmarks do dlib na mesma ordem de _MODEL_POINTS_3D
_POSE_LANDMARKS = (30, 8, 36, 45, 48, 54)


def _estimate_head_pose(shape: _Shape, img_shape: tuple[int, ...]) -> HeadPose | None:
    """Estima pose da cabeça (pitch/yaw/roll) via PnP a partir dos 68 landmarks.

    Args:
        shape: Objeto dlib shape_predictor com os 68 pontos.
        img_shape: Shape da imagem (H, W, C).

    Returns:
        HeadPose com ângulos em graus, ou None se solvePnP falhar.
    """
    image_points: NDArray[np.float64] = np.array(
        [(shape.part(i).x, shape.part(i).y) for i in _POSE_LANDMARKS],
        dtype=np.float64,
    )
    h, w = img_shape[:2]
    return _head_pose_from_points(image_points, (h, w))


def _head_pose_from_points(
    image_points: NDArray[np.float64], img_size: tuple[int, int]
) -> HeadPose | None:
    """Parte geométrica da pose: recebe os 6 pontos 2D (ordem de _POSE_LANDMARKS).

    Referencial: o da **pessoa filmada**, com a imagem não espelhada (como o navegador
    captura). "Direita" é a direita dela, que aparece à esquerda da imagem.

    Convenção de sinais (graus):

    - ``pitch > 0``: olhando para cima (nariz para cima, queixo se aproxima da câmera);
      ``pitch < 0``: olhando para baixo (queixo se afasta da câmera).
    - ``yaw > 0``: virado para a direita da pessoa (o nariz vai para a esquerda da imagem);
      ``yaw < 0``: virado para a esquerda dela.
    - ``roll > 0``: cabeça girada no sentido horário na imagem. Não entra em ``direction``.

    ``direction`` é "Frente" quando ``|pitch|`` e ``|yaw|`` ficam abaixo de
    ``_POSE_THRESHOLD_DEG``; senão vale o eixo que mais se moveu (yaw em caso de empate).

    O solver é o SQPNP: o ITERATIVE sem estimativa inicial converge para a solução
    espelhada, com a cabeça atrás da câmera. Solução com ``tvec[2] <= 0`` é rejeitada.

    Args:
        image_points: Array (6, 2) com nariz, queixo, olhos e cantos da boca em pixels.
        img_size: Altura e largura da imagem (H, W).

    Returns:
        HeadPose com ângulos em graus, ou None se o solvePnP falhar ou devolver uma
        solução fisicamente impossível (rosto atrás da câmera).
    """
    h, w = img_size

    focal_length = float(w)
    camera_matrix: NDArray[np.float64] = np.array(
        [[focal_length, 0.0, w / 2.0], [0.0, focal_length, h / 2.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    dist_coeffs: NDArray[np.float64] = np.zeros((4, 1), dtype=np.float64)

    success, rotation_vec, translation_vec = cv2.solvePnP(
        _MODEL_POINTS_3D,
        image_points,
        camera_matrix,
        dist_coeffs,
        flags=cv2.SOLVEPNP_SQPNP,
    )

    if not success or float(translation_vec[2, 0]) <= 0.0:
        return None

    # R leva o modelo (convenção da câmera) para a câmera. Rosto frontal ⇒ R = identidade.
    # Decomposição R = Ry(a) · Rx(b) · Rz(c), nos eixos da câmera (X direita, Y baixo,
    # Z frente). Expandindo o produto: R[1,2] = -sen(b); R[0,2]/R[2,2] = tg(a);
    # R[1,0]/R[1,1] = tg(c).
    rot, _ = cv2.Rodrigues(rotation_vec)
    b = float(np.arcsin(np.clip(-rot[1, 2], -1.0, 1.0)))
    a = float(np.arctan2(rot[0, 2], rot[2, 2]))
    c = float(np.arctan2(rot[1, 0], rot[1, 1]))

    # Rx(b) com b > 0 leva o eixo Y (queixo) para +Z: o queixo se afasta e o nariz aponta
    # para baixo. Como pitch > 0 é "para cima", pitch = -b.
    pitch = -float(np.degrees(b))
    # Ry(a) com a > 0 leva o nariz (-Z) para -X, a esquerda da imagem, que é a direita da
    # pessoa: yaw = a.
    yaw = float(np.degrees(a))
    # Rz(c) com c > 0 leva +X para +Y (Y para baixo): giro horário na imagem.
    roll = float(np.degrees(c))

    if abs(yaw) < _POSE_THRESHOLD_DEG and abs(pitch) < _POSE_THRESHOLD_DEG:
        direction = "Frente"
    elif abs(yaw) >= abs(pitch):
        direction = "Virado para direita" if yaw > 0 else "Virado para esquerda"
    else:
        direction = "Olhando para cima" if pitch > 0 else "Olhando para baixo"

    return HeadPose(
        pitch=round(pitch, 1),
        yaw=round(yaw, 1),
        roll=round(roll, 1),
        direction=direction,
    )


def _draw_region(
    annotated: ImageBGR,
    pts: list[tuple[int, int]],
    indices: range,
    *,
    closed: bool = False,
) -> None:
    """Liga os landmarks de uma região do rosto com linhas."""
    region_pts = [pts[i] for i in indices]
    for i in range(len(region_pts) - 1):
        cv2.line(annotated, region_pts[i], region_pts[i + 1], (100, 220, 255), 1)
    if closed and len(region_pts) > 1:
        cv2.line(annotated, region_pts[-1], region_pts[0], (100, 220, 255), 1)


def _track_with_dlib(
    img: ImageBGR, detector: _Detector, predictor: _Predictor, *, mirrored: bool = False
) -> tuple[list[TrackedFace], ImageBGR]:
    """Detecta landmarks usando dlib (68 pontos) e estima pose."""
    gray = np.asarray(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), dtype=np.uint8)
    annotated: ImageBGR = img.copy()
    faces: list[TrackedFace] = []

    for det in detector(gray, 1):
        shape = predictor(gray, det)
        pts: list[tuple[int, int]] = [(shape.part(i).x, shape.part(i).y) for i in range(68)]

        # Desenha landmarks
        for x, y in pts:
            cv2.circle(annotated, (x, y), 2, (0, 255, 200), -1)

        # Conecta regiões
        _draw_region(annotated, pts, range(0, 17))
        _draw_region(annotated, pts, range(17, 22))
        _draw_region(annotated, pts, range(22, 27))
        _draw_region(annotated, pts, range(27, 36))
        _draw_region(annotated, pts, range(36, 42), closed=True)
        _draw_region(annotated, pts, range(42, 48), closed=True)
        _draw_region(annotated, pts, range(48, 61), closed=True)
        _draw_region(annotated, pts, range(61, 68), closed=True)

        x1, y1, x2, y2 = det.left(), det.top(), det.right(), det.bottom()
        cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 200, 255), 2)

        head_pose = _estimate_head_pose(shape, img.shape)

        if head_pose:
            label = (
                f"{head_pose.direction} | "
                f"P:{head_pose.pitch:.0f} Y:{head_pose.yaw:.0f} R:{head_pose.roll:.0f}"
            )
            draw_label(annotated, label, (x1, y1 - 8), 0.45, (0, 200, 255), mirrored=mirrored)

        faces.append(
            TrackedFace(
                landmarks=[LandmarkPoint(x=x, y=y) for x, y in pts],
                head_pose=head_pose,
                box=BoundingBox(top=y1, right=x2, bottom=y2, left=x1),
            )
        )

    return faces, annotated


def _track_fallback(img: ImageBGR) -> tuple[list[TrackedFace], ImageBGR]:
    """Fallback sem dlib: usa face_recognition para localização."""
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    annotated: ImageBGR = img.copy()

    locations: list[tuple[int, int, int, int]] = face_recognition.face_locations(rgb)
    faces: list[TrackedFace] = []

    for top, right, bottom, left in locations:
        cv2.rectangle(annotated, (left, top), (right, bottom), (0, 200, 255), 2)
        faces.append(
            TrackedFace(
                landmarks=[],
                head_pose=None,
                box=BoundingBox(top=top, right=right, bottom=bottom, left=left),
            )
        )

    return faces, annotated


@router.post(
    "/landmarks",
    response_model=TrackingResult,
    summary="Landmarks e pose da cabeça",
    dependencies=[Depends(limit_image_concurrency)],
)
def get_landmarks(payload: ImagePayload) -> TrackingResult:
    """Detecta os 68 landmarks faciais e estima pitch/yaw/roll da cabeça.

    Requer o modelo ``shape_predictor_68_face_landmarks.dat`` na pasta ``models/``.
    Se o dlib ou o modelo não estiverem disponíveis, faz fallback para detecção simples
    via face_recognition e explica o motivo em ``landmarks_status``.
    """
    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    state = _LANDMARKS
    if state.detector is not None and state.predictor is not None:
        faces, annotated = _track_with_dlib(
            img, state.detector, state.predictor, mirrored=payload.mirrored
        )
    else:
        faces, annotated = _track_fallback(img)

    return TrackingResult(
        landmarks_available=state.available,
        landmarks_status=state.status,
        faces=faces,
        annotated_image=encode_image(annotated),
    )
