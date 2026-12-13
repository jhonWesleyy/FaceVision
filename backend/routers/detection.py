"""Router de detecção de rostos via Haar Cascade."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException

from models.schemas import DetectionResult, ImagePayload
from services.face_service import decode_image, detect_faces_opencv, encode_image
from services.limits import limit_image_concurrency

router = APIRouter()


@router.post(
    "/detect",
    response_model=DetectionResult,
    summary="Detectar rostos",
    dependencies=[Depends(limit_image_concurrency)],
)
def detect_faces(payload: ImagePayload) -> DetectionResult:
    """Detecta rostos na imagem e retorna bounding boxes, tamanho relativo e imagem anotada.

    - Usa Haar Cascade frontal do OpenCV.
    - A imagem anotada é retornada em Base64 JPEG.
    """
    start = time.perf_counter()

    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    faces, annotated = detect_faces_opencv(img, mirrored=payload.mirrored)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

    try:
        annotated_b64 = encode_image(annotated)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return DetectionResult(
        faces=faces,
        face_count=len(faces),
        processing_time_ms=elapsed_ms,
        annotated_image=annotated_b64,
    )
