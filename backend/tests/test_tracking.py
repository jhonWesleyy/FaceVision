"""Testes de integração — POST /api/tracking/landmarks"""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

_URL = "/api/tracking/landmarks"


class TestTrackingEndpoint:
    def test_blank_returns_200(self, client: TestClient, blank_image_b64: str) -> None:
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200

    def test_response_schema(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert isinstance(data["landmarks_available"], bool)
        assert isinstance(data["faces"], list)
        assert isinstance(data["annotated_image"], str)

    def test_blank_no_faces(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert data["faces"] == []

    def test_annotated_is_valid_base64(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert len(base64.b64decode(data["annotated_image"])) > 0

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
