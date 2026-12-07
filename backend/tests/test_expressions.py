"""Testes de integração — POST /api/expressions/analyze"""

from __future__ import annotations

import base64
import logging
from typing import TYPE_CHECKING

import cv2
import face_recognition
import pytest

import routers.expressions as expressions_module
from models.schemas import BoundingBox, ExpressionResult
from tests.conftest import make_blank_image

if TYPE_CHECKING:
    import numpy as np
    from fastapi.testclient import TestClient
    from numpy.typing import NDArray

_URL = "/api/expressions/analyze"


class TestExpressionsEndpoint:
    def test_blank_returns_200(self, client: TestClient, blank_image_b64: str) -> None:
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200

    def test_response_schema(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert isinstance(data["faces"], list)
        assert isinstance(data["annotated_image"], str)
        assert isinstance(data["method_used"], str)

    def test_blank_no_faces(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert data["faces"] == []

    def test_annotated_is_valid_base64(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert len(base64.b64decode(data["annotated_image"])) > 0

    def test_heuristic_when_deepface_missing(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(expressions_module, "DEEPFACE_AVAILABLE", False)
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert data["method_used"].startswith("Heurística")

    def test_accepts_data_url(self, client: TestClient, blank_image_data_url: str) -> None:
        resp = client.post(_URL, json={"image": blank_image_data_url})
        assert resp.status_code == 200

    def test_invalid_image_returns_400(self, client: TestClient) -> None:
        resp = client.post(_URL, json={"image": "nao_e_base64!!!!"})
        assert resp.status_code == 400

    def test_missing_field_returns_422(self, client: TestClient) -> None:
        resp = client.post(_URL, json={})
        assert resp.status_code == 422

    def test_get_not_allowed(self, client: TestClient) -> None:
        resp = client.get(_URL)
        assert resp.status_code == 405


# ── DeepFace simulado (o pacote real não é instalado nos testes) ─────────────

_EMOTIONS = {
    "angry": 1.0,
    "disgust": 0.5,
    "fear": 1.5,
    "happy": 90.0,
    "sad": 2.0,
    "surprise": 3.0,
    "neutral": 2.0,
}


def _deepface_face(face_confidence: float = 0.95) -> dict[str, object]:
    return {
        "emotion": dict(_EMOTIONS),
        "dominant_emotion": "happy",
        "region": {"x": 10, "y": 20, "w": 50, "h": 60},
        "face_confidence": face_confidence,
    }


class _FakeDeepFace:
    """Substituto de ``deepface.DeepFace`` com resposta ou exceção configuráveis."""

    def __init__(self, response: object = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls = 0

    def analyze(self, _img: object, **_kwargs: object) -> object:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.response


def _use_deepface(monkeypatch: pytest.MonkeyPatch, fake: _FakeDeepFace) -> None:
    monkeypatch.setattr(expressions_module, "DEEPFACE_AVAILABLE", True)
    monkeypatch.setattr(expressions_module, "_DeepFace", fake, raising=False)


def _one_face_for_heuristic(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_locations(_rgb: NDArray[np.uint8]) -> list[tuple[int, int, int, int]]:
        return [(20, 120, 120, 20)]

    monkeypatch.setattr(face_recognition, "face_locations", fake_locations)


class TestDeepFace:
    def test_success_reports_deepface(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _use_deepface(monkeypatch, _FakeDeepFace(response=[_deepface_face()]))
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200
        data = resp.json()
        assert data["method_used"].startswith("DeepFace")
        assert len(data["faces"]) == 1
        face = data["faces"][0]
        assert face["method"] == "deepface"
        assert face["expression"] == "Feliz"
        assert face["confidence"] == pytest.approx(0.9)
        assert face["face_box"] == {"top": 20, "left": 10, "bottom": 80, "right": 60}

    def test_single_dict_response_is_accepted(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _use_deepface(monkeypatch, _FakeDeepFace(response=_deepface_face()))
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert len(data["faces"]) == 1

    def test_no_face_is_not_an_error(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _use_deepface(monkeypatch, _FakeDeepFace(response=[_deepface_face(face_confidence=0)]))
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200
        data = resp.json()
        assert data["faces"] == []
        assert data["method_used"].startswith("DeepFace")

    def test_exception_falls_back_to_heuristic(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = _FakeDeepFace(error=RuntimeError("modelo indisponível"))
        _use_deepface(monkeypatch, fake)
        _one_face_for_heuristic(monkeypatch)
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200
        data = resp.json()
        assert fake.calls == 1
        assert data["method_used"] == "Heurística OpenCV (DeepFace falhou nesta imagem)"
        assert len(data["faces"]) == 1
        assert data["faces"][0]["method"] == "heuristic"

    @pytest.mark.parametrize(
        "response",
        [None, "texto", [{"emotion": "x"}], [{"emotion": {"happy": "muito"}}]],
        ids=["none", "texto", "emotion-nao-dict", "score-texto"],
    )
    def test_malformed_response_falls_back(
        self,
        client: TestClient,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
        response: object,
    ) -> None:
        _use_deepface(monkeypatch, _FakeDeepFace(response=response))
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert data["method_used"] == "Heurística OpenCV (DeepFace falhou nesta imagem)"
        assert all(face["method"] == "heuristic" for face in data["faces"])

    def test_no_usable_fallback_returns_500(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _use_deepface(monkeypatch, _FakeDeepFace(error=RuntimeError("falha no modelo")))

        def broken_locations(_rgb: NDArray[np.uint8]) -> list[tuple[int, int, int, int]]:
            raise RuntimeError("dlib indisponível")

        monkeypatch.setattr(face_recognition, "face_locations", broken_locations)
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 500
        assert resp.json()["detail"] == "Não foi possível analisar as expressões desta imagem."

    def test_heuristic_failure_without_deepface_returns_500(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(expressions_module, "DEEPFACE_AVAILABLE", False)

        def broken_locations(_rgb: NDArray[np.uint8]) -> list[tuple[int, int, int, int]]:
            raise RuntimeError("dlib indisponível")

        monkeypatch.setattr(face_recognition, "face_locations", broken_locations)
        assert client.post(_URL, json={"image": blank_image_b64}).status_code == 500

    def test_logs_without_sensitive_data(
        self,
        client: TestClient,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        secret = "detalhe-interno-da-entrada"
        _use_deepface(monkeypatch, _FakeDeepFace(error=ValueError(secret)))
        with caplog.at_level(logging.WARNING, logger="routers.expressions"):
            client.post(_URL, json={"image": blank_image_b64})
        assert "DeepFace falhou (ValueError)" in caplog.text
        assert secret not in caplog.text
        assert blank_image_b64[:40] not in caplog.text


class TestAnnotatedLabel:
    def _face(self, method: str) -> ExpressionResult:
        return ExpressionResult(
            expression="Feliz",
            scores={"Feliz": 0.5, "Neutro": 0.3, "Surpresa": 0.2},
            confidence=0.5,
            method=method,
            face_box=BoundingBox(top=10, right=60, bottom=60, left=10),
        )

    def _texts(self, monkeypatch: pytest.MonkeyPatch, method: str) -> list[str]:
        texts: list[str] = []
        monkeypatch.setattr(cv2, "putText", lambda _img, text, *_a: texts.append(text))
        expressions_module._annotate(make_blank_image(), [self._face(method)])
        return texts

    def test_heuristic_label_is_estimate_without_percent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert self._texts(monkeypatch, "heuristic") == ["Feliz (estimativa)"]

    def test_deepface_label_is_decimal_score_without_percent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert self._texts(monkeypatch, "deepface") == ["Feliz (score 0.50)"]
