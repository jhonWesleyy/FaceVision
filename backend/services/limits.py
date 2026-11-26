"""Limite global de concorrência para as rotas que processam imagem.

Atrás do proxy do Vite e do Ngrok todo cliente chega como ``127.0.0.1``, então limitar por IP
não funciona (e confiar em ``X-Forwarded-For`` sem validação permite burlar). Em vez disso, um
semáforo global limita quantas imagens são processadas ao mesmo tempo no processo: sem vaga,
a requisição recebe **429** com ``Retry-After`` imediatamente, sem fila.

Vale para o modelo suportado (um único processo uvicorn). O máximo vem de
``FACEVISION_MAX_CONCURRENT`` (padrão 2); valor inválido derruba a inicialização.

Também fica aqui o limite de tamanho do corpo HTTP (``BodySizeLimitMiddleware``): o uvicorn
não limita o corpo e o ``max_length`` do Pydantic só roda depois de o JSON inteiro estar na
memória.
"""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from models.schemas import MAX_IMAGE_B64_CHARS

if TYPE_CHECKING:
    from collections.abc import Generator

    from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_CONCURRENT_ENV = "FACEVISION_MAX_CONCURRENT"
DEFAULT_MAX_CONCURRENT = 2
RETRY_AFTER_SECONDS = 1
BUSY_MESSAGE = "Servidor ocupado processando outras imagens. Tente de novo em instantes."


def parse_max_concurrent(raw: str | None) -> int:
    """Converte o valor da variável de ambiente no máximo de requisições simultâneas.

    Args:
        raw: Valor de ``FACEVISION_MAX_CONCURRENT`` (None ou vazio usa o padrão).

    Returns:
        Inteiro maior ou igual a 1.

    Raises:
        ValueError: valor não inteiro ou menor que 1.
    """
    if raw is None or not raw.strip():
        return DEFAULT_MAX_CONCURRENT
    try:
        value = int(raw.strip())
    except ValueError:
        value = 0
    if value < 1:
        raise ValueError(f"{MAX_CONCURRENT_ENV} deve ser um inteiro maior ou igual a 1.")
    return value


class ConcurrencyLimiter:
    """Semáforo sem espera: ``try_acquire`` devolve False quando não há vaga."""

    def __init__(self, max_concurrent: int) -> None:
        if max_concurrent < 1:
            raise ValueError("O limite de concorrência deve ser maior ou igual a 1.")
        self.max_concurrent = max_concurrent
        self._semaphore = threading.BoundedSemaphore(max_concurrent)

    def try_acquire(self) -> bool:
        """Ocupa uma vaga se houver; nunca bloqueia."""
        return self._semaphore.acquire(blocking=False)

    def release(self) -> None:
        """Libera uma vaga ocupada por ``try_acquire``."""
        self._semaphore.release()


# Instância do processo; os testes podem trocá-la via monkeypatch.
image_limiter = ConcurrencyLimiter(parse_max_concurrent(os.environ.get(MAX_CONCURRENT_ENV)))


def limit_image_concurrency() -> Generator[None, None, None]:
    """Dependência FastAPI: ocupa uma vaga durante a requisição ou responde 429.

    Raises:
        HTTPException: 429 com ``Retry-After`` quando todas as vagas estão ocupadas.
    """
    limiter = image_limiter
    if not limiter.try_acquire():
        raise HTTPException(
            status_code=429,
            detail=BUSY_MESSAGE,
            headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
        )
    try:
        yield
    finally:
        limiter.release()


# ── Tamanho do corpo HTTP ─────────────────────────────────────────────────────

# Maior campo é a imagem (MAX_IMAGE_B64_CHARS bytes, Base64 é ASCII); 64 KiB cobrem o resto do
# JSON (nome até 100 caracteres mesmo escapado, tolerância, chaves e espaços) com folga.
MAX_REQUEST_BODY_BYTES = MAX_IMAGE_B64_CHARS + 64 * 1024
BODY_TOO_LARGE_MESSAGE = (
    "Requisição grande demais: o corpo pode ter no máximo cerca de "
    f"{MAX_REQUEST_BODY_BYTES // 1_000_000} MB. Envie uma imagem menor."
)


class BodySizeLimitMiddleware:
    """Middleware ASGI que responde **413** quando o corpo passa de ``max_bytes``.

    **Com ``Content-Length`` acima do limite** (é assim que o navegador envia), o corpo é lido
    e **descartado** até o fim antes da resposta 413, que sai com ``Connection: close``.
    Responder sem ler e fechar a conexão funciona com um cliente direto, mas atrás de um
    proxy (o do Vite, o do Ngrok) o proxy ainda está enviando o corpo quando a conexão cai e
    devolve 500 sem corpo, em vez do 413. Descartar não acumula nada na memória (cada pedaço
    é jogado fora ao chegar). O descarte tem teto de ``2 * max_bytes``: acima disso para de
    ler e responde 413 com ``Connection: close`` assim mesmo, para um corpo gigante (ou um
    ``Content-Length`` mentiroso) não prender o servidor lendo bytes inúteis. Se o cliente
    desconectar durante o descarte, não há a quem responder.

    **Sem ``Content-Length``** (corpo chunked), conta os bytes à medida que chegam e
    interrompe ao passar do limite lançando ``HTTPException``: é o único tipo que o FastAPI
    repassa durante a leitura do corpo (qualquer outro vira 400 "error parsing the body"); o
    ``ExceptionMiddleware``, que fica dentro deste, transforma em resposta 413.
    """

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = Headers(scope=scope).get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            if await self._discard_body(receive):
                response = JSONResponse(
                    status_code=413,
                    content={"detail": BODY_TOO_LARGE_MESSAGE},
                    headers={"Connection": "close"},
                )
                await response(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise HTTPException(status_code=413, detail=BODY_TOO_LARGE_MESSAGE)
            return message

        await self.app(scope, limited_receive, send)

    async def _discard_body(self, receive: Receive) -> bool:
        """Lê e descarta o corpo até o fim ou até ``2 * max_bytes``.

        Returns:
            False se o cliente desconectou (não há a quem responder); True caso contrário.
        """
        cap = 2 * self.max_bytes
        discarded = 0
        while discarded <= cap:
            message = await receive()
            if message["type"] == "http.disconnect":
                return False
            discarded += len(message.get("body", b""))
            if not message.get("more_body", False):
                break
        return True
