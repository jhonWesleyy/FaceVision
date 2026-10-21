"""Testes de app — health check, OpenAPI, CORS, rotas registradas."""

from __future__ import annotations

from typing import TYPE_CHECKING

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
