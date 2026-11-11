"""Autenticação por chave de API para as rotas protegidas.

Protege as rotas que alteram o banco e as que leem dados biométricos armazenados
(listar nomes e reconhecer pessoas).

Sem ``from __future__ import annotations``: o FastAPI precisa avaliar
``Header()`` em tempo de execução.
"""

import os
import secrets
from typing import Annotated

from fastapi import Header, HTTPException

API_KEY_ENV = "FACEVISION_API_KEY"


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Exige o header X-API-Key igual a FACEVISION_API_KEY.

    Falha fechada: sem a variável configurada no servidor, nenhuma rota protegida responde.

    Raises:
        HTTPException: 503 se a chave não estiver configurada; 401 se ausente ou inválida.
    """
    expected = os.environ.get(API_KEY_ENV)
    if not expected:
        raise HTTPException(
            status_code=503,
            detail=f"Rotas protegidas desativadas: {API_KEY_ENV} não configurada no servidor.",
        )
    if x_api_key is None or not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Chave de API ausente ou inválida.")
