"""Testes dos rótulos para exibição espelhada (modo selfie) — campo ``mirrored``.

O frontend mostra a imagem anotada com ``scaleX(-1)``. Com ``mirrored=True`` o backend
escreve os rótulos invertidos, para que fiquem legíveis depois desse espelhamento,
sem mexer nas caixas, nas coordenadas do JSON nem na pose.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

import cv2
import face_recognition
import numpy as np
import pytest

import routers.expressions as expressions_module
from models.schemas import BoundingBox, ExpressionResult, HeadPose
from routers import recognition, tracking
from routers.tracking import LandmarksState
from services import face_service
from services.face_service import LABEL_FONT, draw_label
from tests.conftest import make_blank_image

if TYPE_CHECKING:
    from fastapi.testclient import TestClient
    from numpy.typing import NDArray

_TEXT = "Rosto (50x50px)"
_ORG = (40, 60)
_SCALE = 0.5


def _label_width() -> int:
    (width, _), _ = cv2.getTextSize(_TEXT, LABEL_FONT, _SCALE, 1)
    return int(width)


def _blank() -> NDArray[np.uint8]:
    return np.zeros((120, 240, 3), dtype=np.uint8)


def _record_mirrored(monkeypatch: pytest.MonkeyPatch, module: object) -> list[bool]:
    """Troca ``draw_label`` do módulo por um espião que guarda o ``mirrored`` recebido."""
    calls: list[bool] = []

    def spy(*_args: object, mirrored: bool = False, **_kwargs: object) -> None:
        calls.append(mirrored)

    monkeypatch.setattr(module, "draw_label", spy)
    return calls


class TestDrawLabel:
    def test_sem_espelhar_igual_ao_puttext(self) -> None:
        expected = _blank()
        cv2.putText(expected, _TEXT, _ORG, LABEL_FONT, _SCALE, (0, 220, 180), 1)
        img = _blank()
        draw_label(img, _TEXT, _ORG, _SCALE, (0, 220, 180))
        assert np.array_equal(img, expected)

    def test_espelhado_e_o_texto_normal_invertido_no_mesmo_lugar(self) -> None:
        normal = _blank()
        draw_label(normal, _TEXT, _ORG, _SCALE, (255, 255, 255))
        mirrored = _blank()
        draw_label(mirrored, _TEXT, _ORG, _SCALE, (255, 255, 255), mirrored=True)

        x0, x1 = _ORG[0], _ORG[0] + _label_width()
        assert not np.array_equal(mirrored, normal)
        assert np.array_equal(mirrored[:, x0:x1], normal[:, x0:x1][:, ::-1])
        # Fora da faixa do texto nada é desenhado.
        assert not mirrored[:, :x0].any()
        assert not mirrored[:, x1:].any()

    def test_espelhado_preserva_o_resto_da_imagem(self) -> None:
        img = _blank()
        img[:, :] = (30, 60, 90)
        cv2.rectangle(img, (2, 2), (237, 117), (0, 255, 0), 2)
        before = img.copy()
        draw_label(img, _TEXT, _ORG, _SCALE, (255, 255, 255), mirrored=True)

        x0, x1 = _ORG[0], _ORG[0] + _label_width()
        assert not np.array_equal(img[:, x0:x1], before[:, x0:x1])
        assert np.array_equal(img[:, :x0], before[:, :x0])
        assert np.array_equal(img[:, x1:], before[:, x1:])


class TestDeteccao:
    @pytest.fixture
    def _um_rosto(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = SimpleNamespace(detectMultiScale=lambda *_a, **_k: [(100, 60, 80, 80)])
        monkeypatch.setattr(face_service, "_face_cascade", fake)

    @pytest.mark.usefixtures("_um_rosto")
    @pytest.mark.parametrize(("body", "expected"), [({}, False), ({"mirrored": True}, True)])
    def test_repassa_mirrored(
        self,
        client: TestClient,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
        body: dict[str, bool],
        expected: bool,
    ) -> None:
        calls = _record_mirrored(monkeypatch, face_service)
        resp = client.post("/api/detection/detect", json={"image": blank_image_b64, **body})
        assert resp.status_code == 200
        assert calls == [expected]

    @pytest.mark.usefixtures("_um_rosto")
    def test_caixas_iguais_com_e_sem_espelhar(self) -> None:
        img = make_blank_image()
        faces, _ = face_service.detect_faces_opencv(img)
        faces_mirrored, _ = face_service.detect_faces_opencv(img, mirrored=True)
        assert faces == faces_mirrored


class TestReconhecimento:
    @pytest.mark.parametrize(("body", "expected"), [({}, False), ({"mirrored": True}, True)])
    def test_repassa_mirrored(
        self,
        client: TestClient,
        populated_faces_db: str,
        blank_image_b64: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
        body: dict[str, bool],
        expected: bool,
    ) -> None:
        monkeypatch.setattr(face_recognition, "face_locations", lambda _rgb: [(20, 80, 80, 20)])
        monkeypatch.setattr(
            face_recognition, "face_encodings", lambda _rgb, locs: [np.zeros(128) for _ in locs]
        )
        calls = _record_mirrored(monkeypatch, recognition)
        resp = client.post(
            "/api/recognition/recognize",
            json={"image": blank_image_b64, **body},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert calls == [expected]


class TestExpressoes:
    @pytest.mark.parametrize(("body", "expected"), [({}, False), ({"mirrored": True}, True)])
    def test_repassa_mirrored(
        self,
        client: TestClient,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
        body: dict[str, bool],
        expected: bool,
    ) -> None:
        face = ExpressionResult(
            expression="Feliz",
            scores={"Feliz": 0.5, "Neutro": 0.5},
            confidence=0.5,
            method="heuristic",
            face_box=BoundingBox(top=10, right=60, bottom=60, left=10),
        )
        monkeypatch.setattr(expressions_module, "DEEPFACE_AVAILABLE", False)
        monkeypatch.setattr(expressions_module, "_run_heuristic", lambda _img: [face])
        calls = _record_mirrored(monkeypatch, expressions_module)
        resp = client.post("/api/expressions/analyze", json={"image": blank_image_b64, **body})
        assert resp.status_code == 200
        assert calls == [expected]


class _FakePoint:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


class _FakeRect:
    def left(self) -> int:
        return 20

    def top(self) -> int:
        return 20

    def right(self) -> int:
        return 100

    def bottom(self) -> int:
        return 100


class _FakeShape:
    def part(self, index: int, /) -> _FakePoint:
        return _FakePoint(30 + index, 30 + index // 2)


class TestLandmarks:
    @pytest.mark.parametrize(("body", "expected"), [({}, False), ({"mirrored": True}, True)])
    def test_repassa_mirrored(
        self,
        client: TestClient,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
        body: dict[str, bool],
        expected: bool,
    ) -> None:
        state = LandmarksState(
            detector=lambda _img, _up: [_FakeRect()],
            predictor=lambda _img, _rect: _FakeShape(),
            status=None,
        )
        monkeypatch.setattr(tracking, "_LANDMARKS", state)
        monkeypatch.setattr(
            tracking,
            "_estimate_head_pose",
            lambda _shape, _shape_img: HeadPose(pitch=0, yaw=0, roll=0, direction="Frente"),
        )
        calls = _record_mirrored(monkeypatch, tracking)
        resp = client.post("/api/tracking/landmarks", json={"image": blank_image_b64, **body})
        assert resp.status_code == 200
        assert calls == [expected]
