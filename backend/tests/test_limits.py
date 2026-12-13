"""Testes — services/limits.py e o 429 das rotas de imagem."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import TYPE_CHECKING

import pytest

import routers.detection as detection_module
import services.limits as limits
from services.face_service import detect_faces_opencv
from services.limits import (
    BODY_TOO_LARGE_MESSAGE,
    BUSY_MESSAGE,
    DEFAULT_MAX_CONCURRENT,
    BodySizeLimitMiddleware,
    ConcurrencyLimiter,
    parse_max_concurrent,
)

if TYPE_CHECKING:
    from fastapi.testclient import TestClient
    from starlette.types import Message, Receive, Scope, Send

    from models.schemas import FaceBox
    from services.face_service import ImageBGR

# Rota, corpo extra e se exige chave
_IMAGE_ROUTES: list[tuple[str, dict[str, object]]] = [
    ("/api/detection/detect", {}),
    ("/api/recognition/register", {"name": "Fulano"}),
    ("/api/recognition/recognize", {}),
    ("/api/tracking/landmarks", {}),
    ("/api/expressions/analyze", {}),
]


@pytest.fixture
def busy_limiter(monkeypatch: pytest.MonkeyPatch) -> ConcurrencyLimiter:
    """Limitador de capacidade 1 já ocupado (todas as vagas em uso)."""
    limiter = ConcurrencyLimiter(1)
    assert limiter.try_acquire()
    monkeypatch.setattr(limits, "image_limiter", limiter)
    return limiter


class TestParse:
    @pytest.mark.parametrize("raw", [None, "", "   "])
    def test_default(self, raw: str | None) -> None:
        assert parse_max_concurrent(raw) == DEFAULT_MAX_CONCURRENT == 2

    @pytest.mark.parametrize(("raw", "expected"), [("1", 1), (" 4 ", 4), ("16", 16)])
    def test_valid(self, raw: str, expected: int) -> None:
        assert parse_max_concurrent(raw) == expected

    @pytest.mark.parametrize("raw", ["0", "-1", "dois", "1.5"])
    def test_invalid_raises(self, raw: str) -> None:
        with pytest.raises(ValueError, match="FACEVISION_MAX_CONCURRENT"):
            parse_max_concurrent(raw)


class TestLimiter:
    def test_respects_maximum(self) -> None:
        limiter = ConcurrencyLimiter(2)
        assert limiter.try_acquire()
        assert limiter.try_acquire()
        assert not limiter.try_acquire()
        limiter.release()
        assert limiter.try_acquire()

    def test_rejects_zero(self) -> None:
        with pytest.raises(ValueError):
            ConcurrencyLimiter(0)


class TestBusyRoutes:
    @pytest.mark.parametrize(("path", "extra"), _IMAGE_ROUTES)
    def test_full_returns_429_and_recovers(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        busy_limiter: ConcurrencyLimiter,
        path: str,
        extra: dict[str, object],
    ) -> None:
        body = {"image": blank_image_b64, **extra}

        resp = client.post(path, json=body, headers=auth_headers)
        assert resp.status_code == 429
        assert resp.headers["Retry-After"] == "1"
        assert resp.json()["detail"] == BUSY_MESSAGE
        # O servidor continua respondendo enquanto as vagas estão ocupadas.
        assert client.get("/health").status_code == 200

        busy_limiter.release()
        resp = client.post(path, json=body, headers=auth_headers)
        assert resp.status_code != 429

    def test_auth_runs_before_limit(
        self, client: TestClient, blank_image_b64: str, busy_limiter: ConcurrencyLimiter
    ) -> None:
        resp = client.post("/api/recognition/recognize", json={"image": blank_image_b64})
        assert resp.status_code == 401

    def test_list_is_not_limited(
        self,
        client: TestClient,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        busy_limiter: ConcurrencyLimiter,
    ) -> None:
        resp = client.get("/api/recognition/registered", headers=auth_headers)
        assert resp.status_code == 200

    def test_slot_is_released_after_error(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        limiter = ConcurrencyLimiter(1)
        monkeypatch.setattr(limits, "image_limiter", limiter)
        assert client.post("/api/detection/detect", json={"image": "!!"}).status_code == 400
        assert limiter.try_acquire()


class TestConcurrentRequests:
    def test_excess_request_gets_429_while_first_runs(
        self,
        client: TestClient,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(limits, "image_limiter", ConcurrencyLimiter(1))
        started = threading.Event()
        finish = threading.Event()

        def blocking_detect(
            img: ImageBGR, *, mirrored: bool = False
        ) -> tuple[list[FaceBox], ImageBGR]:
            started.set()
            assert finish.wait(timeout=5)
            return detect_faces_opencv(img, mirrored=mirrored)

        monkeypatch.setattr(detection_module, "detect_faces_opencv", blocking_detect)

        statuses: list[int] = []

        def first_request() -> None:
            resp = client.post("/api/detection/detect", json={"image": blank_image_b64})
            statuses.append(resp.status_code)

        thread = threading.Thread(target=first_request)
        thread.start()
        try:
            assert started.wait(timeout=5)
            second = client.post("/api/detection/detect", json={"image": blank_image_b64})
            assert second.status_code == 429
            assert client.get("/health").status_code == 200
        finally:
            finish.set()
            thread.join(timeout=5)

        assert statuses == [200]
        third = client.post("/api/detection/detect", json={"image": blank_image_b64})
        assert third.status_code == 200


# ── BodySizeLimitMiddleware: descarte do corpo antes do 413 ──────────────────


class _Recorder:
    """ASGI fake: entrega o corpo em pedaços e registra a ordem de receive/send."""

    def __init__(self, chunks: list[bytes], *, disconnect_after: int | None = None) -> None:
        self.chunks = chunks
        self.disconnect_after = disconnect_after
        self.events: list[str] = []
        self.sent: list[Message] = []
        self._next = 0

    async def receive(self) -> Message:
        if self.disconnect_after is not None and self._next >= self.disconnect_after:
            self.events.append("disconnect")
            return {"type": "http.disconnect"}
        i = self._next
        self._next += 1
        self.events.append(f"recv{i}")
        more = i < len(self.chunks) - 1
        return {"type": "http.request", "body": self.chunks[i], "more_body": more}

    async def send(self, message: Message) -> None:
        self.events.append(str(message["type"]))
        self.sent.append(message)


async def _app_must_not_run(_scope: Scope, _receive: Receive, _send: Send) -> None:
    raise AssertionError("a aplicação não deve ser chamada com corpo acima do limite")


def _scope(content_length: int) -> Scope:
    return {
        "type": "http",
        "method": "POST",
        "path": "/api/detection/detect",
        "headers": [(b"content-length", str(content_length).encode())],
    }


def _run(rec: _Recorder, max_bytes: int, content_length: int) -> None:
    middleware = BodySizeLimitMiddleware(_app_must_not_run, max_bytes=max_bytes)
    asyncio.run(middleware(_scope(content_length), rec.receive, rec.send))


class TestBodyDiscard:
    def test_body_is_consumed_before_413(self) -> None:
        rec = _Recorder([b"A" * 40] * 4)  # 160 bytes, limite 100 (abaixo do teto de 200)
        _run(rec, max_bytes=100, content_length=160)

        assert rec.events[:4] == ["recv0", "recv1", "recv2", "recv3"]
        assert rec.events[4] == "http.response.start"
        start = rec.sent[0]
        assert start["status"] == 413
        assert (b"connection", b"close") in start["headers"]
        body = b"".join(m.get("body", b"") for m in rec.sent[1:])
        assert json.loads(body)["detail"] == BODY_TOO_LARGE_MESSAGE

    def test_stops_reading_above_twice_the_limit(self) -> None:
        rec = _Recorder([b"A" * 60] * 10)  # 600 bytes; teto 2 * 100 = 200
        _run(rec, max_bytes=100, content_length=600)

        reads = [e for e in rec.events if e.startswith("recv")]
        assert len(reads) == 4  # 240 bytes > 200: parou sem ler os 10 pedaços
        assert rec.sent[0]["status"] == 413
        assert (b"connection", b"close") in rec.sent[0]["headers"]

    def test_client_disconnect_during_discard_sends_nothing(self) -> None:
        rec = _Recorder([b"A" * 40] * 4, disconnect_after=2)
        _run(rec, max_bytes=100, content_length=160)

        assert rec.events == ["recv0", "recv1", "disconnect"]
        assert rec.sent == []
