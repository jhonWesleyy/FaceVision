"""Testes de integração — POST /api/expressions/analyze"""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

import routers.expressions as expressions_module

if TYPE_CHECKING:
    import pytest
    from fastapi.testclient import TestClient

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
