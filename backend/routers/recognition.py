"""Router de reconhecimento e registro de rostos."""

from __future__ import annotations

import unicodedata

import cv2
import face_recognition
import numpy as np
from fastapi import APIRouter, Depends, HTTPException

from models.schemas import (
    BoundingBox,
    DeleteResult,
    RecognizedFace,
    RecognizePayload,
    RecognizeResult,
    RegisteredList,
    RegisterPayload,
    RegisterResult,
)
from services.auth import require_api_key
from services.face_service import decode_image, encode_image
from services.limits import limit_image_concurrency
from services.storage import FaceEncoding, edit_known_faces, load_known_faces

router = APIRouter()

# Cores BGR para anotação
_COLOR_KNOWN: tuple[int, int, int] = (0, 255, 100)
_COLOR_UNKNOWN: tuple[int, int, int] = (0, 80, 255)


@router.post(
    "/register",
    response_model=RegisterResult,
    summary="Registrar rosto",
    dependencies=[Depends(require_api_key), Depends(limit_image_concurrency)],
)
def register_face(payload: RegisterPayload) -> RegisterResult:
    """Registra um novo rosto associado a um nome no banco de embeddings.

    O nome já chega normalizado (strip + NFC) pelo schema. Nome já cadastrado — inclusive
    um legado gravado em outra forma Unicode — retorna 409: o rosto existente nunca é
    sobrescrito. A foto precisa ter exatamente um rosto (422 com mensagens distintas).
    """
    name = payload.name
    # Pré-checagem sem trava: evita processar a imagem à toa.
    _ensure_name_available(name, load_known_faces())

    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    # Detecção e embedding (pesados) ficam fora da trava do banco.
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    locations: list[tuple[int, int, int, int]] = face_recognition.face_locations(rgb)

    if not locations:
        raise HTTPException(status_code=422, detail="Nenhum rosto detectado na imagem.")
    if len(locations) > 1:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Mais de um rosto detectado ({len(locations)}). "
                "Envie uma foto com apenas uma pessoa."
            ),
        )

    encodings: list[FaceEncoding] = face_recognition.face_encodings(rgb, locations)
    if len(encodings) != 1:
        raise HTTPException(status_code=422, detail="Não foi possível extrair o rosto da imagem.")

    with edit_known_faces() as known:
        # Re-checa sob a trava: outro cadastro do mesmo nome pode ter terminado antes.
        _ensure_name_available(name, known)
        known[name] = encodings[0]

    return RegisterResult(
        success=True,
        message=f"Rosto de '{name}' registrado com sucesso!",
        name=name,
    )


def _ensure_name_available(name: str, known: dict[str, FaceEncoding]) -> None:
    """Levanta 409 se o nome (comparado em strip + NFC) já estiver cadastrado."""
    existing = {unicodedata.normalize("NFC", k.strip()) for k in known}
    if name in existing:
        raise HTTPException(
            status_code=409,
            detail=f"'{name}' já está registrado. Remova antes de registrar de novo.",
        )


@router.post(
    "/recognize",
    response_model=RecognizeResult,
    summary="Reconhecer rostos",
    dependencies=[Depends(require_api_key), Depends(limit_image_concurrency)],
)
def recognize_faces(payload: RecognizePayload) -> RecognizeResult:
    """Reconhece rostos na imagem comparando com o banco de embeddings registrados.

    Exige chave: identifica pessoas a partir de dados biométricos armazenados.
    """
    try:
        img = decode_image(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {exc}") from exc

    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    locations: list[tuple[int, int, int, int]] = face_recognition.face_locations(rgb)
    encodings: list[FaceEncoding] = face_recognition.face_encodings(rgb, locations)

    known = load_known_faces()
    known_names = list(known.keys())
    known_encs = list(known.values())

    recognized: list[RecognizedFace] = []
    unknown_count = 0
    annotated = img.copy()

    for enc, loc in zip(encodings, locations, strict=True):
        top, right, bottom, left = loc
        name = "Desconhecido"
        confidence = 0.0

        if known_encs:
            distances: FaceEncoding = face_recognition.face_distance(known_encs, enc)
            best_idx = int(np.argmin(distances))
            best_dist = float(distances[best_idx])

            if best_dist <= payload.tolerance:
                name = known_names[best_idx]
                confidence = round(1.0 - best_dist, 3)
            else:
                unknown_count += 1
        else:
            unknown_count += 1

        color = _COLOR_KNOWN if name != "Desconhecido" else _COLOR_UNKNOWN
        cv2.rectangle(annotated, (left, top), (right, bottom), color, 2)
        cv2.rectangle(annotated, (left, bottom - 30), (right, bottom), color, cv2.FILLED)

        # Similaridade (1 - distância), não probabilidade: sem "%" para não sugerir isso.
        label = f"{name} (sim. {confidence:.2f})" if name != "Desconhecido" else name
        cv2.putText(
            annotated,
            label,
            (left + 4, bottom - 8),
            cv2.FONT_HERSHEY_DUPLEX,
            0.5,
            (255, 255, 255),
            1,
        )

        if name != "Desconhecido":
            recognized.append(
                RecognizedFace(
                    name=name,
                    confidence=confidence,
                    location=BoundingBox(top=top, right=right, bottom=bottom, left=left),
                )
            )

    return RecognizeResult(
        recognized=recognized,
        unknown_count=unknown_count,
        annotated_image=encode_image(annotated),
    )


@router.get(
    "/registered",
    response_model=RegisteredList,
    summary="Listar rostos registrados",
    dependencies=[Depends(require_api_key)],
)
def list_registered() -> RegisteredList:
    """Lista todos os nomes de rostos registrados no banco (exige chave)."""
    known = load_known_faces()
    return RegisteredList(names=list(known.keys()), total=len(known))


@router.delete(
    "/registered/{name:path}",
    response_model=DeleteResult,
    summary="Remover rosto registrado",
    dependencies=[Depends(require_api_key)],
)
def delete_registered(name: str) -> DeleteResult:
    """Remove um rosto registrado pelo nome exato.

    A rota usa ``{name:path}`` para que nomes legados com ``/`` (cadastrados antes da
    validação atual) também possam ser removidos.
    """
    with edit_known_faces() as known:
        if name not in known:
            raise HTTPException(status_code=404, detail=f"'{name}' não encontrado.")
        del known[name]

    return DeleteResult(success=True, message=f"'{name}' removido com sucesso.")


@router.delete(
    "/registered",
    response_model=DeleteResult,
    summary="Limpar todos os rostos",
    dependencies=[Depends(require_api_key)],
)
def clear_all_registered() -> DeleteResult:
    """Remove todos os rostos registrados (só pela API; não há botão na interface).

    Um banco inválido é recusado (500) em vez de sobrescrito.
    """
    with edit_known_faces() as known:
        known.clear()
    return DeleteResult(success=True, message="Todos os rostos foram removidos.")
