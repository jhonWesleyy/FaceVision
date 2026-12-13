"""Utilitários de processamento de imagem para o FaceVision."""

from __future__ import annotations

import base64
import io

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps, UnidentifiedImageError

from models.schemas import FaceBox

# Tipos de imagem usados internamente
ImageBGR = NDArray[np.uint8]

# Limite de resolução (proteção contra bomba de descompressão). Vale para o total de
# pixels, então 1080x1920 (retrato) também é aceito.
MAX_IMAGE_PIXELS = 1920 * 1080

# Formatos aceitos do cliente (o frontend envia JPEG); menos parsers expostos
_ALLOWED_FORMATS = ["JPEG", "PNG", "WEBP"]

# Classificadores Haar Cascade do OpenCV
_face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"  # type: ignore[attr-defined]
)
_eye_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_eye.xml"  # type: ignore[attr-defined]
)


def decode_image(b64_string: str) -> ImageBGR:
    """Decodifica uma imagem Base64 (com ou sem prefixo data URL) para array NumPy BGR.

    Args:
        b64_string: String Base64, com ou sem prefixo ``data:image/...;base64,``.

    Returns:
        Array NumPy BGR de dtype uint8.

    Raises:
        ValueError: Quando a string não pode ser decodificada como imagem válida
            ou a imagem excede ``MAX_IMAGE_PIXELS``.
    """
    if "," in b64_string:
        b64_string = b64_string.split(",", maxsplit=1)[1]

    try:
        raw_bytes = base64.b64decode(b64_string)
    except Exception as exc:
        raise ValueError(f"Base64 inválido: {exc}") from exc

    # O Pillow faz tudo: lê só o cabeçalho (Image.open é preguiçoso), checa a resolução
    # antes de alocar a imagem e só então decodifica. Usar o mesmo parser para checar e
    # decodificar evita que um arquivo "poliglota" pareça pequeno para um parser e
    # enorme para outro. Não usamos OPENCV_IO_MAX_IMAGE_PIXELS porque o OpenCV só lê
    # essa variável no primeiro `import cv2`, o que depende da ordem de imports.
    try:
        with Image.open(io.BytesIO(raw_bytes), formats=_ALLOWED_FORMATS) as probe:
            _check_resolution(*probe.size)
            # exif_transpose mantém o comportamento do antigo cv2.IMREAD_COLOR,
            # que aplicava a orientação EXIF (fotos de celular).
            rgb = ImageOps.exif_transpose(probe).convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError("Formato de imagem não reconhecido ou arquivo corrompido.") from exc

    # RGB → BGR (convenção do OpenCV), em memória contígua
    return np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8)[:, :, ::-1])


def _check_resolution(width: int, height: int) -> None:
    """Lança ValueError se a imagem passar de ``MAX_IMAGE_PIXELS``."""
    if width * height > MAX_IMAGE_PIXELS:
        raise ValueError(f"Imagem grande demais: {width}x{height} px (máximo 1920x1080).")


def encode_image(img: ImageBGR, quality: int = 85) -> str:
    """Codifica um array NumPy BGR em string Base64 JPEG.

    Args:
        img: Imagem BGR como array NumPy uint8.
        quality: Qualidade JPEG de 0 a 100 (padrão 85).

    Returns:
        String Base64 sem prefixo data URL.
    """
    success, buffer = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not success:
        raise RuntimeError("Falha ao codificar imagem em JPEG.")
    return base64.b64encode(buffer).decode("utf-8")


# Fonte dos rótulos escritos nas imagens anotadas
LABEL_FONT = cv2.FONT_HERSHEY_DUPLEX


def draw_label(
    img: ImageBGR,
    text: str,
    org: tuple[int, int],
    scale: float,
    color: tuple[int, int, int],
    thickness: int = 1,
    *,
    mirrored: bool = False,
) -> None:
    """Escreve um rótulo na imagem (in-place), na posição ``org`` (canto inferior esquerdo).

    Com ``mirrored=True`` o texto sai invertido horizontalmente, ocupando a mesma faixa
    da imagem: é para o cliente que exibe a imagem espelhada (modo selfie), onde ele volta
    a ficar legível. O resto da imagem não muda.
    """
    if not mirrored:
        cv2.putText(img, text, org, LABEL_FONT, scale, color, thickness)
        return
    # Escreve na imagem espelhada, na posição espelhada, e desfaz o espelhamento.
    (text_width, _), _ = cv2.getTextSize(text, LABEL_FONT, scale, thickness)
    flipped: ImageBGR = np.ascontiguousarray(cv2.flip(img, 1))
    mirrored_org = (img.shape[1] - org[0] - int(text_width), org[1])
    cv2.putText(flipped, text, mirrored_org, LABEL_FONT, scale, color, thickness)
    img[:] = cv2.flip(flipped, 1)


def detect_faces_opencv(img: ImageBGR, *, mirrored: bool = False) -> tuple[list[FaceBox], ImageBGR]:
    """Detecta rostos usando Haar Cascade e retorna bounding boxes e imagem anotada.

    Args:
        img: Imagem BGR de entrada. Não é modificada.
        mirrored: Rótulos invertidos para exibição espelhada (ver ``draw_label``).

    Returns:
        Tupla (lista de FaceBox, imagem anotada BGR).
    """
    gray = np.asarray(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), dtype=np.uint8)
    annotated: ImageBGR = img.copy()

    detections = _face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(30, 30),
        flags=cv2.CASCADE_SCALE_IMAGE,
    )

    results: list[FaceBox] = []

    if len(detections) == 0:
        return results, annotated

    img_area = img.shape[0] * img.shape[1]
    color_main = (0, 220, 180)
    color_corner = (0, 255, 150)

    for x, y, w, h in detections:
        # Retângulo principal
        cv2.rectangle(annotated, (x, y), (x + w, y + h), color_main, 2)

        # Cantos estilizados
        corner_len = min(w, h) // 5
        thickness = 3
        for cx, cy, dx, dy in [
            (x, y, 1, 1),
            (x + w, y, -1, 1),
            (x, y + h, 1, -1),
            (x + w, y + h, -1, -1),
        ]:
            cv2.line(annotated, (cx, cy), (cx + dx * corner_len, cy), color_corner, thickness)
            cv2.line(annotated, (cx, cy), (cx, cy + dy * corner_len), color_corner, thickness)

        # Label
        label = f"Rosto ({w}x{h}px)"
        draw_label(annotated, label, (x, y - 8), 0.5, color_main, mirrored=mirrored)

        # Olhos dentro da região do rosto
        roi_gray: NDArray[np.uint8] = gray[y : y + h, x : x + w]
        eyes = _eye_cascade.detectMultiScale(
            roi_gray, scaleFactor=1.1, minNeighbors=10, minSize=(15, 15)
        )
        for ex, ey, ew, _ in eyes:
            center = (x + ex + ew // 2, y + ey + ew // 2)
            cv2.circle(annotated, center, ew // 2, (255, 200, 0), 1)

        # Tamanho relativo ao quadro (heurística, não é probabilidade): o Haar Cascade não
        # devolve confiança. Vai no campo `confidence` por compatibilidade do schema.
        confidence = min(float(w * h) / (img_area * 0.08), 1.0)
        confidence = max(confidence, 0.5)

        results.append(
            FaceBox(
                x=int(x), y=int(y), width=int(w), height=int(h), confidence=round(confidence, 2)
            )
        )

    return results, annotated
