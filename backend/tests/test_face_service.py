"""Testes unitários — services/face_service.py"""

from __future__ import annotations

import base64
import io

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image

from services.face_service import (
    MAX_IMAGE_PIXELS,
    decode_image,
    detect_faces_opencv,
    encode_image,
)
from tests.conftest import img_to_b64, img_to_data_url, make_blank_image, make_face_image

ImageBGR = NDArray[np.uint8]


class TestDecodeImage:
    def test_decode_plain_base64(self) -> None:
        result = decode_image(img_to_b64(make_blank_image()))
        assert isinstance(result, np.ndarray)
        assert result.ndim == 3

    def test_decode_data_url(self) -> None:
        result = decode_image(img_to_data_url(make_blank_image()))
        assert isinstance(result, np.ndarray)

    def test_decode_preserves_shape(self) -> None:
        img = make_blank_image(width=320, height=240)
        result = decode_image(img_to_b64(img))
        assert result.shape == (240, 320, 3)

    def test_decode_invalid_raises(self) -> None:
        with pytest.raises((ValueError, Exception)):
            decode_image("isso_nao_e_base64!!!!")

    def test_decode_empty_raises(self) -> None:
        with pytest.raises((ValueError, Exception)):
            decode_image("")

    @pytest.mark.parametrize("w,h", [(64, 64), (160, 120), (640, 480)])
    def test_decode_various_sizes(self, w: int, h: int) -> None:
        img = make_blank_image(width=w, height=h)
        result = decode_image(img_to_b64(img))
        assert result.shape[:2] == (h, w)


class TestEncodeImage:
    def test_encode_returns_string(self) -> None:
        img = make_blank_image()
        b64 = encode_image(img)
        assert isinstance(b64, str)
        assert len(b64) > 0

    def test_encode_decode_roundtrip(self) -> None:
        img = make_blank_image(width=100, height=100)
        b64 = encode_image(img)
        recovered = decode_image(b64)
        assert recovered.shape == img.shape


class TestDetectFacesOpencv:
    def test_blank_returns_empty(self) -> None:
        faces, annotated = detect_faces_opencv(make_blank_image())
        assert faces == []
        assert isinstance(annotated, np.ndarray)

    def test_returns_tuple(self) -> None:
        result = detect_faces_opencv(make_blank_image())
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_annotated_same_shape(self) -> None:
        img = make_blank_image(width=320, height=240)
        _, annotated = detect_faces_opencv(img)
        assert annotated.shape == img.shape

    def test_face_result_has_correct_fields(self) -> None:
        faces, _ = detect_faces_opencv(make_face_image())
        for face in faces:
            assert hasattr(face, "x")
            assert hasattr(face, "y")
            assert hasattr(face, "width")
            assert hasattr(face, "height")
            assert hasattr(face, "confidence")

    def test_confidence_in_range(self) -> None:
        faces, _ = detect_faces_opencv(make_face_image())
        for face in faces:
            assert 0.0 <= face.confidence <= 1.0

    def test_bounding_box_within_image(self) -> None:
        img = make_face_image(width=320, height=240)
        faces, _ = detect_faces_opencv(img)
        for face in faces:
            assert face.x >= 0
            assert face.y >= 0
            assert face.x + face.width <= 320
            assert face.y + face.height <= 240

    def test_does_not_mutate_input(self) -> None:
        img = make_face_image()
        original = img.copy()
        detect_faces_opencv(img)
        assert np.array_equal(img, original)

    def test_noise_image_does_not_crash(self) -> None:
        rng = np.random.default_rng(0)
        img: ImageBGR = rng.integers(0, 255, (240, 320, 3), dtype=np.uint8)
        faces, annotated = detect_faces_opencv(img)
        assert isinstance(faces, list)
        assert isinstance(annotated, np.ndarray)


class TestDecodeImageResolutionLimit:
    def test_max_pixels_is_full_hd(self) -> None:
        assert MAX_IMAGE_PIXELS == 1920 * 1080

    def test_accepts_exactly_full_hd(self) -> None:
        result = decode_image(img_to_b64(make_blank_image(width=1920, height=1080)))
        assert result.shape == (1080, 1920, 3)

    def test_accepts_portrait_full_hd(self) -> None:
        result = decode_image(img_to_b64(make_blank_image(width=1080, height=1920)))
        assert result.shape == (1920, 1080, 3)

    def test_rejects_above_limit(self) -> None:
        with pytest.raises(ValueError, match="grande demais"):
            decode_image(img_to_b64(make_blank_image(width=2000, height=1200)))


def _encode_with_pillow(img: Image.Image, fmt: str, **save_kwargs: object) -> str:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **save_kwargs)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class TestDecodeImageSingleParser:
    def test_rejects_format_outside_allowlist(self) -> None:
        bmp = _encode_with_pillow(Image.new("RGB", (64, 48), (10, 20, 30)), "BMP")
        with pytest.raises(ValueError, match="Formato"):
            decode_image(bmp)

    @pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
    def test_accepts_allowed_formats(self, fmt: str) -> None:
        result = decode_image(_encode_with_pillow(Image.new("RGB", (64, 48)), fmt))
        assert result.shape == (48, 64, 3)
        assert result.dtype == np.uint8

    def test_returns_bgr_channel_order(self) -> None:
        red = _encode_with_pillow(Image.new("RGB", (8, 8), (255, 0, 0)), "PNG")
        assert tuple(decode_image(red)[0, 0]) == (0, 0, 255)

    def test_applies_exif_orientation(self) -> None:
        img = Image.new("RGB", (320, 240))
        exif = img.getexif()
        exif[0x0112] = 6  # Orientation: girar 90° no sentido horário
        result = decode_image(_encode_with_pillow(img, "JPEG", exif=exif))
        assert result.shape == (320, 240, 3)
