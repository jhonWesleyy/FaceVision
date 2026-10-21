"""Testes de integração — /api/recognition/*"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from fastapi.testclient import TestClient


class TestListRegistered:
    def test_list_empty_db(self, client: TestClient, tmp_faces_db: str) -> None:
        resp = client.get("/api/recognition/registered")
        assert resp.status_code == 200
        data = resp.json()
        assert "names" in data
        assert "total" in data

    def test_list_total_matches_names(self, client: TestClient, populated_faces_db: str) -> None:
        data = client.get("/api/recognition/registered").json()
        assert data["total"] == len(data["names"])

    def test_list_contains_registered_name(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        data = client.get("/api/recognition/registered").json()
        assert "TestUser" in data["names"]


class TestDeleteRegistered:
    def test_delete_existing_returns_200(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_removes_from_list(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        data = client.get("/api/recognition/registered").json()
        assert "TestUser" not in data["names"]

    def test_delete_nonexistent_returns_404(
        self, client: TestClient, tmp_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.delete("/api/recognition/registered/NinguemAqui", headers=auth_headers)
        assert resp.status_code == 404

    def test_delete_twice_returns_404(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        resp = client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        assert resp.status_code == 404


class TestRegisterFace:
    def test_register_invalid_image_returns_400(
        self, client: TestClient, tmp_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": "invalido!!!!", "name": "X"},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_register_missing_name_returns_422(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.post(
            "/api/recognition/register", json={"image": blank_image_b64}, headers=auth_headers
        )
        assert resp.status_code == 422

    def test_register_blank_image_returns_422(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "Fulano"},
            headers=auth_headers,
        )
        assert resp.status_code == 422


class TestRecognizeFace:
    def test_recognize_invalid_image_returns_400(
        self, client: TestClient, tmp_faces_db: str
    ) -> None:
        resp = client.post("/api/recognition/recognize", json={"image": "invalido!!!!"})
        assert resp.status_code == 400

    def test_recognize_blank_returns_200(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        resp = client.post("/api/recognition/recognize", json={"image": blank_image_b64})
        assert resp.status_code == 200

    def test_recognize_response_schema(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        data = client.post("/api/recognition/recognize", json={"image": blank_image_b64}).json()
        assert "recognized" in data
        assert "unknown_count" in data
        assert "annotated_image" in data

    def test_recognize_blank_no_faces(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        data = client.post("/api/recognition/recognize", json={"image": blank_image_b64}).json()
        assert data["recognized"] == []
        assert data["unknown_count"] == 0

    @pytest.mark.parametrize("tolerance", [0.3, 0.5, 0.6, 0.9])
    def test_recognize_valid_tolerances(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str, tolerance: float
    ) -> None:
        resp = client.post(
            "/api/recognition/recognize", json={"image": blank_image_b64, "tolerance": tolerance}
        )
        assert resp.status_code == 200

    def test_recognize_missing_image_returns_422(
        self, client: TestClient, tmp_faces_db: str
    ) -> None:
        resp = client.post("/api/recognition/recognize", json={})
        assert resp.status_code == 422


class TestWriteAuth:
    def test_register_without_key_returns_401(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        resp = client.post(
            "/api/recognition/register", json={"image": blank_image_b64, "name": "Fulano"}
        )
        assert resp.status_code == 401

    def test_register_wrong_key_returns_401(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "Fulano"},
            headers={"X-API-Key": "chave-errada"},
        )
        assert resp.status_code == 401

    def test_register_without_server_key_returns_503(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("FACEVISION_API_KEY")
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "Fulano"},
            headers=auth_headers,
        )
        assert resp.status_code == 503

    def test_delete_one_without_key_returns_401(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        resp = client.delete("/api/recognition/registered/TestUser")
        assert resp.status_code == 401
        names = client.get("/api/recognition/registered").json()["names"]
        assert "TestUser" in names

    def test_delete_all_without_key_returns_401(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        resp = client.delete("/api/recognition/registered")
        assert resp.status_code == 401
        assert client.get("/api/recognition/registered").json()["total"] == 1

    def test_delete_all_with_key_returns_200(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.delete("/api/recognition/registered", headers=auth_headers)
        assert resp.status_code == 200
        assert client.get("/api/recognition/registered").json()["total"] == 0

    def test_list_stays_open_without_key(self, client: TestClient, tmp_faces_db: str) -> None:
        assert client.get("/api/recognition/registered").status_code == 200


class TestRegisterDuplicate:
    def test_duplicate_name_returns_409(
        self,
        client: TestClient,
        blank_image_b64: str,
        populated_faces_db: str,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "TestUser"},
            headers=auth_headers,
        )
        assert resp.status_code == 409
        assert client.get("/api/recognition/registered").json()["total"] == 1
