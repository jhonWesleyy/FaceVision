"""Testes de integração — POST /api/detection/detect"""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

from tests.conftest import img_to_b64, make_blank_image

if TYPE_CHECKING:
    from fastapi.testclient import TestClient


class TestDetectionEndpoint:
    def test_health_check(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_detect_blank_returns_200(self, client: TestClient, blank_image_b64: str) -> None:
        resp = client.post("/api/detection/detect", json={"image": blank_image_b64})
        assert resp.status_code == 200

    def test_detect_blank_no_faces(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post("/api/detection/detect", json={"image": blank_image_b64}).json()
        assert data["face_count"] == 0
        assert data["faces"] == []

    def test_detect_response_schema(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post("/api/detection/detect", json={"image": blank_image_b64}).json()
        assert "faces" in data
        assert "face_count" in data
        assert "processing_time_ms" in data
        assert "annotated_image" in data

    def test_detect_processing_time_positive(
        self, client: TestClient, blank_image_b64: str
    ) -> None:
        data = client.post("/api/detection/detect", json={"image": blank_image_b64}).json()
        assert data["processing_time_ms"] > 0

    def test_detect_annotated_is_valid_base64(
        self, client: TestClient, blank_image_b64: str
    ) -> None:
        data = client.post("/api/detection/detect", json={"image": blank_image_b64}).json()
        decoded = base64.b64decode(data["annotated_image"])
        assert len(decoded) > 0

    def test_detect_accepts_data_url(self, client: TestClient, blank_image_data_url: str) -> None:
        resp = client.post("/api/detection/detect", json={"image": blank_image_data_url})
        assert resp.status_code == 200

    def test_detect_face_count_matches_faces(self, client: TestClient, face_image_b64: str) -> None:
        data = client.post("/api/detection/detect", json={"image": face_image_b64}).json()
        assert data["face_count"] == len(data["faces"])

    def test_detect_confidence_in_range(self, client: TestClient, face_image_b64: str) -> None:
        data = client.post("/api/detection/detect", json={"image": face_image_b64}).json()
        for face in data["faces"]:
            assert 0.0 <= face["confidence"] <= 1.0

    def test_detect_invalid_image_returns_400(self, client: TestClient) -> None:
        resp = client.post("/api/detection/detect", json={"image": "nao_e_base64!!!!"})
        assert resp.status_code == 400

    def test_detect_missing_field_returns_422(self, client: TestClient) -> None:
        resp = client.post("/api/detection/detect", json={})
        assert resp.status_code == 422

    def test_detect_get_not_allowed(self, client: TestClient) -> None:
        resp = client.get("/api/detection/detect")
        assert resp.status_code == 405

    def test_detect_image_above_pixel_limit_returns_400(self, client: TestClient) -> None:
        big = img_to_b64(make_blank_image(width=2000, height=1200))
        resp = client.post("/api/detection/detect", json={"image": big})
        assert resp.status_code == 400
        assert "grande demais" in resp.json()["detail"]
