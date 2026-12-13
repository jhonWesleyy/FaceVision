"""Schemas Pydantic compartilhados entre os módulos do FaceVision."""

import unicodedata
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

# ── Compartilhados ────────────────────────────────────────────────────────────

# Limite do campo image (string Base64, com ou sem prefixo data URL): 5 milhões de caracteres.
# Medido em 2026-11-24 (JPEG qualidade 85, como o navegador envia, imagens sintéticas):
#   640x480 (frame da câmera): 17 mil (cena lisa) a 311 mil caracteres (ruído puro, pior caso);
#   1920x1080 (máximo de pixels aceito em decode_image), ruído puro: 2,09 milhões.
# Mantido: cobre qualquer JPEG dentro de MAX_IMAGE_PIXELS com folga e, no pior caso, custa
# ~5 MB de texto + 3,75 MB decodificados por requisição (limitadas a FACEVISION_MAX_CONCURRENT).
# Um PNG de 1920x1080 com ruído (~8,3 milhões) é recusado, o que é aceitável: o frontend
# envia JPEG. O corpo HTTP inteiro é limitado antes, em services/limits.py.
MAX_IMAGE_B64_CHARS = 5_000_000
_MAX_CHARS_PT = f"{MAX_IMAGE_B64_CHARS:_}".replace("_", ".")  # 5.000.000
IMAGE_TOO_LARGE_MESSAGE = (
    f"Imagem grande demais: o Base64 pode ter no máximo {_MAX_CHARS_PT} caracteres "
    "(cerca de 3,7 MB de imagem). Envie uma imagem menor."
)


def _check_image_size(value: str) -> str:
    """Recusa (422) Base64 acima do limite com mensagem em português."""
    if len(value) > MAX_IMAGE_B64_CHARS:
        raise PydanticCustomError("imagem_grande", IMAGE_TOO_LARGE_MESSAGE)
    return value


MIRRORED_DESCRIPTION = (
    "O cliente exibe a imagem anotada espelhada (modo selfie): os rótulos vêm invertidos "
    "para ficarem legíveis depois do espelhamento. Caixas, coordenadas e pose não mudam."
)

# Tipo único do campo de imagem dos payloads; o maxLength continua no OpenAPI.
ImageBase64 = Annotated[
    str,
    AfterValidator(_check_image_size),
    Field(json_schema_extra={"maxLength": MAX_IMAGE_B64_CHARS}),
]


class ImagePayload(BaseModel):
    """Payload base para endpoints que recebem imagem em Base64."""

    image: ImageBase64 = Field(
        ..., description="Imagem codificada em Base64 (com ou sem prefixo data URL)."
    )
    mirrored: bool = Field(default=False, description=MIRRORED_DESCRIPTION)


class BoundingBox(BaseModel):
    """Coordenadas de um rosto detectado."""

    top: int
    right: int
    bottom: int
    left: int


# ── Detection ────────────────────────────────────────────────────────────────


class FaceBox(BaseModel):
    """Rosto detectado com posição e indicador de tamanho relativo."""

    x: int
    y: int
    width: int
    height: int
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Tamanho relativo (heurística, não é probabilidade): área do rosto dividida por "
            "8% da área do quadro, limitada a 0,5-1,0. O Haar Cascade não dá confiança; o "
            "nome do campo foi mantido por compatibilidade."
        ),
    )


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

    image: ImageBase64 = Field(..., description="Imagem em Base64.")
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

    image: ImageBase64 = Field(..., description="Imagem em Base64.")
    tolerance: float = Field(default=0.6, ge=0.1, le=1.0, description="Tolerância de comparação.")
    mirrored: bool = Field(default=False, description=MIRRORED_DESCRIPTION)


class RegisterResult(BaseModel):
    """Resultado do registro de rosto."""

    success: bool
    message: str
    name: str


class RecognizedFace(BaseModel):
    """Rosto identificado com similaridade e localização."""

    name: str
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Similaridade = 1 - distância euclidiana entre os embeddings (rosto da imagem e "
            "cadastro mais próximo). Não é probabilidade de a identificação estar correta. "
            "Nome do campo mantido por compatibilidade."
        ),
    )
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
    landmarks_status: str | None = Field(
        default=None,
        description=(
            "Motivo de os landmarks estarem indisponíveis (dlib ausente, modelo ausente ou "
            "falha ao carregar); None quando disponíveis."
        ),
    )
    faces: list[TrackedFace]
    annotated_image: str


# ── Expressions ──────────────────────────────────────────────────────────────


class ExpressionResult(BaseModel):
    """Expressão detectada em um rosto."""

    expression: str
    scores: dict[str, float] = Field(
        ...,
        description=(
            "method='deepface': scores de saída do modelo por expressão (0-1), "
            "não são probabilidades calibradas. "
            "method='heuristic': valores fixos escolhidos por brilho e contraste do rosto, "
            "uma estimativa aproximada; não são probabilidades nem medida estatística."
        ),
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Score da expressão dominante, com o mesmo significado de `scores` "
            "(na heurística é um valor fixo, não uma confiança)."
        ),
    )
    method: str = Field(..., description="'deepface' ou 'heuristic'.")
    face_box: BoundingBox


class ExpressionsResponse(BaseModel):
    """Resultado do endpoint de análise de expressões."""

    faces: list[ExpressionResult]
    annotated_image: str
    method_used: str
