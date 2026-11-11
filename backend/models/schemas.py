"""Schemas Pydantic compartilhados entre os módulos do FaceVision."""

import unicodedata

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

# ── Compartilhados ────────────────────────────────────────────────────────────

# Limite do campo image (string Base64, com ou sem prefixo data URL): ~5 MB
MAX_IMAGE_B64_CHARS = 5_000_000


class ImagePayload(BaseModel):
    """Payload base para endpoints que recebem imagem em Base64."""

    image: str = Field(
        ...,
        max_length=MAX_IMAGE_B64_CHARS,
        description="Imagem codificada em Base64 (com ou sem prefixo data URL).",
    )


class BoundingBox(BaseModel):
    """Coordenadas de um rosto detectado."""

    top: int
    right: int
    bottom: int
    left: int


# ── Detection ────────────────────────────────────────────────────────────────


class FaceBox(BaseModel):
    """Rosto detectado com posição e confiança."""

    x: int
    y: int
    width: int
    height: int
    confidence: float = Field(..., ge=0.0, le=1.0)


class DetectionResult(BaseModel):
    """Resultado do endpoint de detecção de rostos."""

    faces: list[FaceBox]
    face_count: int = Field(..., ge=0)
    processing_time_ms: float = Field(..., ge=0.0)
    annotated_image: str = Field(..., description="Imagem anotada em Base64.")


# ── Recognition ──────────────────────────────────────────────────────────────


# Limite do nome no cadastro (aplicado também depois da normalização)
MAX_NAME_CHARS = 100


class RegisterPayload(BaseModel):
    """Payload para registrar um novo rosto."""

    image: str = Field(..., max_length=MAX_IMAGE_B64_CHARS, description="Imagem em Base64.")
    name: str = Field(
        ...,
        min_length=1,
        max_length=MAX_NAME_CHARS,
        description="Nome da pessoa (sem '/', sem caracteres de controle).",
    )

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        """Normaliza (strip + NFC) e valida o nome. Única fonte da regra de nomes."""
        name = unicodedata.normalize("NFC", value.strip())
        if not name:
            raise PydanticCustomError("nome_vazio", "Informe um nome (não pode ficar em branco).")
        if len(name) > MAX_NAME_CHARS:
            raise PydanticCustomError(
                "nome_longo", f"O nome pode ter no máximo {MAX_NAME_CHARS} caracteres."
            )
        if "/" in name:
            raise PydanticCustomError("nome_barra", "O nome não pode conter '/'.")
        if any(unicodedata.category(c) == "Cc" for c in name):
            raise PydanticCustomError(
                "nome_controle",
                "O nome não pode conter caracteres de controle (como quebra de linha ou tab).",
            )
        return name


class RecognizePayload(BaseModel):
    """Payload para reconhecer rostos em uma imagem."""

    image: str = Field(..., max_length=MAX_IMAGE_B64_CHARS, description="Imagem em Base64.")
    tolerance: float = Field(default=0.6, ge=0.1, le=1.0, description="Tolerância de comparação.")


class RegisterResult(BaseModel):
    """Resultado do registro de rosto."""

    success: bool
    message: str
    name: str


class RecognizedFace(BaseModel):
    """Rosto identificado com confiança e localização."""

    name: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    location: BoundingBox


class RecognizeResult(BaseModel):
    """Resultado do reconhecimento facial."""

    recognized: list[RecognizedFace]
    unknown_count: int = Field(..., ge=0)
    annotated_image: str


class RegisteredList(BaseModel):
    """Lista de rostos registrados no banco."""

    names: list[str]
    total: int = Field(..., ge=0)


class DeleteResult(BaseModel):
    """Resultado de deleção de rosto registrado."""

    success: bool
    message: str


# ── Tracking ─────────────────────────────────────────────────────────────────


class LandmarkPoint(BaseModel):
    """Coordenada de um ponto facial."""

    x: int
    y: int


class HeadPose(BaseModel):
    """Estimativa de pose da cabeça em ângulos de Euler."""

    pitch: float = Field(..., description="Inclinação vertical (cima/baixo) em graus.")
    yaw: float = Field(..., description="Rotação horizontal (esq/dir) em graus.")
    roll: float = Field(..., description="Rotação lateral em graus.")
    direction: str = Field(..., description="Descrição verbal da direção.")


class TrackedFace(BaseModel):
    """Dados de rastreamento de um rosto."""

    landmarks: list[LandmarkPoint]
    head_pose: HeadPose | None
    box: BoundingBox


class TrackingResult(BaseModel):
    """Resultado do endpoint de landmarks e pose."""

    landmarks_available: bool
    faces: list[TrackedFace]
    annotated_image: str


# ── Expressions ──────────────────────────────────────────────────────────────


class ExpressionResult(BaseModel):
    """Expressão detectada em um rosto."""

    expression: str
    scores: dict[str, float]
    confidence: float = Field(..., ge=0.0, le=1.0)
    method: str
    face_box: BoundingBox


class ExpressionsResponse(BaseModel):
    """Resultado do endpoint de análise de expressões."""

    faces: list[ExpressionResult]
    annotated_image: str
    method_used: str
