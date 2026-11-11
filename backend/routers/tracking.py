"""Router de rastreamento facial — landmarks 68 pontos e estimativa de pose."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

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
from services.face_service import ImageBGR, decode_image, encode_image
from services.limits import limit_image_concurrency

if TYPE_CHECKING:
    from numpy.typing import NDArray

router = APIRouter()

# ── dlib opcional ─────────────────────────────────────────────────────────────
_PREDICTOR_PATH = os.path.join(
    os.path.dirname(__file__), "..", "models", "shape_predictor_68_face_landmarks.dat"
)

try:
    import dlib as _dlib

    _detector = _dlib.get_frontal_face_detector()
    _predictor = _dlib.shape_predictor(_PREDICTOR_PATH)
    LANDMARKS_AVAILABLE = True
except Exception:
    LANDMARKS_AVAILABLE = False

# Pontos 3D de referência do modelo facial canônico (para solvePnP)
_MODEL_POINTS_3D: NDArray[np.float64] = np.array(
    [
        (0.0, 0.0, 0.0),  # Ponta do nariz (30)
        (0.0, -330.0, -65.0),  # Queixo (8)
        (-225.0, 170.0, -135.0),  # Canto olho esquerdo (36)
        (225.0, 170.0, -135.0),  # Canto olho direito (45)
        (-150.0, -150.0, -125.0),  # Canto esquerdo da boca (48)
        (150.0, -150.0, -125.0),  # Canto direito da boca (54)
    ],
    dtype=np.float64,
)


def _estimate_head_pose(shape: object, img_shape: tuple[int, ...]) -> HeadPose | None:
    """Estima pose da cabeça (pitch/yaw/roll) via PnP a partir dos 68 landmarks.

    Args:
        shape: Objeto dlib shape_predictor com os 68 pontos.
        img_shape: Shape da imagem (H, W, C).

    Returns:
        HeadPose com ângulos em graus, ou None se solvePnP falhar.
    """
    h, w = img_shape[:2]

    image_points: NDArray[np.float64] = np.array(
        [
            (shape.part(30).x, shape.part(30).y),  # type: ignore[attr-defined]
            (shape.part(8).x, shape.part(8).y),  # type: ignore[attr-defined]
            (shape.part(36).x, shape.part(36).y),  # type: ignore[attr-defined]
            (shape.part(45).x, shape.part(45).y),  # type: ignore[attr-defined]
            (shape.part(48).x, shape.part(48).y),  # type: ignore[attr-defined]
            (shape.part(54).x, shape.part(54).y),  # type: ignore[attr-defined]
        ],
        dtype=np.float64,
    )

    focal_length = float(w)
    camera_matrix: NDArray[np.float64] = np.array(
        [[focal_length, 0.0, w / 2.0], [0.0, focal_length, h / 2.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    dist_coeffs: NDArray[np.float64] = np.zeros((4, 1), dtype=np.float64)

    success, rotation_vec, _ = cv2.solvePnP(
        _MODEL_POINTS_3D,
        image_points,
        camera_matrix,
        dist_coeffs,
        flags=cv2.SOLVEPNP_ITERATIVE,
    )

    if not success:
        return None

    rotation_mat, _ = cv2.Rodrigues(rotation_vec)

    sy = float(np.sqrt(rotation_mat[0, 0] ** 2 + rotation_mat[1, 0] ** 2))
    pitch = float(np.degrees(np.arctan2(-rotation_mat[2, 1], rotation_mat[2, 2])))
    yaw = float(np.degrees(np.arctan2(rotation_mat[2, 0], sy)))
    roll = float(np.degrees(np.arctan2(rotation_mat[1, 0], rotation_mat[0, 0])))

    if abs(yaw) < 15 and abs(pitch) < 15:
        direction = "Frente"
    elif yaw > 15:
        direction = "Virado para esquerda"
    elif yaw < -15:
        direction = "Virado para direita"
    elif pitch > 15:
        direction = "Olhando para cima"
    else:
        direction = "Olhando para baixo"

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


def _track_with_dlib(img: ImageBGR) -> tuple[list[TrackedFace], ImageBGR]:
    """Detecta landmarks usando dlib (68 pontos) e estima pose."""
    gray = np.asarray(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), dtype=np.uint8)
    annotated: ImageBGR = img.copy()
    faces: list[TrackedFace] = []

    for det in _detector(gray, 1):
        shape = _predictor(gray, det)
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
            cv2.putText(
                annotated, label, (x1, y1 - 8), cv2.FONT_HERSHEY_DUPLEX, 0.45, (0, 200, 255), 1
            )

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
    Se não disponível, faz fallback para detecção simples via face_recognition.
    """
    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    if LANDMARKS_AVAILABLE:
        faces, annotated = _track_with_dlib(img)
    else:
        faces, annotated = _track_fallback(img)

    return TrackingResult(
        landmarks_available=LANDMARKS_AVAILABLE,
        faces=faces,
        annotated_image=encode_image(annotated),
    )
