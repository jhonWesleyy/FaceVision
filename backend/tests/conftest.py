"""Fixtures compartilhadas entre todos os testes do FaceVision."""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from numpy.typing import NDArray

# Garante que o diretório raiz do backend está no path
sys.path.insert(0, str(Path(__file__).parent.parent))

from main import app

ImageBGR = NDArray[np.uint8]


# ── Cliente HTTP ──────────────────────────────────────────────────────────────


@pytest.fixture(scope="session")
def client() -> TestClient:
    """TestClient reutilizado em toda a sessão de testes."""
    with TestClient(app) as c:
        return c


# ── Fábricas de imagem sintética ──────────────────────────────────────────────


def make_blank_image(width: int = 320, height: int = 240) -> ImageBGR:
    """Cria imagem sólida cinza sem rosto."""
    return np.full((height, width, 3), 100, dtype=np.uint8)


def make_face_image(width: int = 320, height: int = 240) -> ImageBGR:
    """Cria imagem sintética com elipse simulando um rosto.

    Suficiente para acionar o Haar Cascade em testes de integração.
    """
    img: ImageBGR = np.full((height, width, 3), (180, 160, 140), dtype=np.uint8)
    cx, cy = width // 2, height // 2
    cv2.ellipse(img, (cx, cy), (60, 75), 0, 0, 360, (220, 190, 160), -1)
    cv2.ellipse(img, (cx - 22, cy - 15), (12, 8), 0, 0, 360, (40, 40, 40), -1)
    cv2.ellipse(img, (cx + 22, cy - 15), (12, 8), 0, 0, 360, (40, 40, 40), -1)
    cv2.ellipse(img, (cx, cy + 25), (20, 10), 0, 0, 180, (140, 80, 80), 2)
    return img


def img_to_b64(img: ImageBGR, quality: int = 85) -> str:
    """Converte NDArray BGR para string Base64 JPEG."""
    _, buffer = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return base64.b64encode(buffer).decode("utf-8")


def img_to_data_url(img: ImageBGR) -> str:
    """Converte NDArray para data URL com prefixo JPEG."""
    return f"data:image/jpeg;base64,{img_to_b64(img)}"


# ── Fixtures de imagem ────────────────────────────────────────────────────────


@pytest.fixture
def blank_image_b64() -> str:
    return img_to_b64(make_blank_image())


@pytest.fixture
def face_image_b64() -> str:
    return img_to_b64(make_face_image())


@pytest.fixture
def blank_image_data_url() -> str:
    return img_to_data_url(make_blank_image())


@pytest.fixture
def face_image_data_url() -> str:
    return img_to_data_url(make_face_image())


# ── Chave de API ──────────────────────────────────────────────────────────────

TEST_API_KEY = "chave-de-teste"


@pytest.fixture(autouse=True)
def _api_key_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configura FACEVISION_API_KEY em todos os testes (os de 503 a removem)."""
    monkeypatch.setenv("FACEVISION_API_KEY", TEST_API_KEY)


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Header de autenticação válido para as rotas de escrita."""
    return {"X-API-Key": TEST_API_KEY}


# ── Banco de rostos temporário ────────────────────────────────────────────────


@pytest.fixture
def tmp_faces_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Redireciona KNOWN_FACES_PATH para arquivo temporário isolado."""
    import services.storage as storage_module

    tmp_file = str(tmp_path / "known_faces.json")
    monkeypatch.setattr(storage_module, "KNOWN_FACES_PATH", tmp_file)

    import routers.recognition as rec_module

    monkeypatch.setattr(rec_module, "KNOWN_FACES_PATH", tmp_file, raising=False)

    return tmp_file


@pytest.fixture
def populated_faces_db(tmp_faces_db: str) -> str:
    """Banco temporário pré-populado com um encoding falso para 'TestUser'."""
    fake_encoding = np.random.default_rng(42).random(128).tolist()
    os.makedirs(os.path.dirname(tmp_faces_db), exist_ok=True)
    with open(tmp_faces_db, "w") as f:
        json.dump({"TestUser": fake_encoding}, f)
    return tmp_faces_db
