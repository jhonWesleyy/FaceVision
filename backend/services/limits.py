"""Limite global de concorrência para as rotas que processam imagem.

Atrás do proxy do Vite e do Ngrok todo cliente chega como ``127.0.0.1``, então limitar por IP
não funciona (e confiar em ``X-Forwarded-For`` sem validação permite burlar). Em vez disso, um
semáforo global limita quantas imagens são processadas ao mesmo tempo no processo: sem vaga,
a requisição recebe **429** com ``Retry-After`` imediatamente, sem fila.

Vale para o modelo suportado (um único processo uvicorn). O máximo vem de
``FACEVISION_MAX_CONCURRENT`` (padrão 2); valor inválido derruba a inicialização.
"""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

from fastapi import HTTPException

if TYPE_CHECKING:
    from collections.abc import Generator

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
