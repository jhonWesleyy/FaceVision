"""Testes de app — health check, OpenAPI, CORS, rotas registradas."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from main import parse_allowed_origins
from models.schemas import MAX_IMAGE_B64_CHARS

if TYPE_CHECKING:
    from fastapi.testclient import TestClient


class TestAppSetup:
    def test_health_ok(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_health_has_version(self, client: TestClient) -> None:
        assert "version" in client.get("/health").json()

    def test_docs_available(self, client: TestClient) -> None:
        assert client.get("/docs").status_code == 200

    def test_openapi_schema_available(self, client: TestClient) -> None:
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        assert "paths" in resp.json()

    def test_all_routers_registered(self, client: TestClient) -> None:
        paths = " ".join(client.get("/openapi.json").json()["paths"].keys())
        for expected in [
            "/api/detection/detect",
            "/api/recognition/register",
            "/api/recognition/recognize",
            "/api/recognition/registered",
            "/api/tracking/landmarks",
            "/api/expressions/analyze",
        ]:
            assert expected in paths

    def test_unknown_route_returns_404(self, client: TestClient) -> None:
        assert client.get("/api/rota-inexistente").status_code == 404

    def test_cors_headers_present(self, client: TestClient) -> None:
        resp = client.options(
            "/api/detection/detect",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert resp.status_code in (200, 204)
        assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"

    def test_cors_rejects_unknown_origin(self, client: TestClient) -> None:
        resp = client.options(
            "/api/detection/detect",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in resp.headers


class TestAllowedOrigins:
    def test_default_when_unset(self) -> None:
        assert parse_allowed_origins(None) == ["http://localhost:5173"]

    def test_default_when_empty(self) -> None:
        assert parse_allowed_origins("") == ["http://localhost:5173"]

    def test_comma_separated(self) -> None:
        raw = "http://localhost:5173,https://abc.ngrok-free.app"
        assert parse_allowed_origins(raw) == [
            "http://localhost:5173",
            "https://abc.ngrok-free.app",
        ]

    def test_strips_spaces_and_drops_empty(self) -> None:
        raw = " http://a.test , ,http://b.test, "
        assert parse_allowed_origins(raw) == ["http://a.test", "http://b.test"]


_IMAGE_ENDPOINTS: list[tuple[str, dict[str, object]]] = [
    ("/api/detection/detect", {}),
    ("/api/recognition/register", {"name": "Fulano"}),
    ("/api/recognition/recognize", {}),
    ("/api/tracking/landmarks", {}),
    ("/api/expressions/analyze", {}),
]


class TestPayloadLimits:
    @pytest.mark.parametrize(("path", "extra"), _IMAGE_ENDPOINTS)
    def test_oversized_image_returns_422(
        self,
        client: TestClient,
        path: str,
        extra: dict[str, object],
        auth_headers: dict[str, str],
    ) -> None:
        payload = {"image": "A" * (MAX_IMAGE_B64_CHARS + 1), **extra}
        resp = client.post(path, json=payload, headers=auth_headers)
        assert resp.status_code == 422
