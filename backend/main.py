"""Aplicação principal do FaceVision Backend."""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from routers import detection, expressions, recognition, tracking
from services.limits import BodySizeLimitMiddleware
from services.storage import FacesDatabaseError, FacesDatabaseWriteError

_DEFAULT_ORIGINS = "http://localhost:5173"


def parse_allowed_origins(raw: str | None) -> list[str]:
    """Converte ALLOWED_ORIGINS (separadas por vírgula) em lista, ignorando vazios."""
    origins = [o.strip() for o in (raw or _DEFAULT_ORIGINS).split(",")]
    return [o for o in origins if o]


app = FastAPI(
    title="FaceVision API",
    description="API de reconhecimento facial em tempo real.",
    version="1.0.0",
)

# Adicionado antes do CORS para ficar dentro dele: a resposta 413 também leva os headers de CORS.
app.add_middleware(BodySizeLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_allowed_origins(os.environ.get("ALLOWED_ORIGINS")),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(FacesDatabaseError)
def faces_database_error_handler(_request: Request, exc: FacesDatabaseError) -> JSONResponse:
    """Responde 500 com mensagem segura; o diagnóstico já foi para o log em storage."""
    if isinstance(exc, FacesDatabaseWriteError):
        detail = "Falha ao gravar o banco de rostos. Nenhuma alteração foi aplicada."
    else:
        detail = (
            "Banco de rostos inválido ou ilegível no servidor. "
            "Corrija ou restaure o arquivo; ele não será sobrescrito automaticamente."
        )
    return JSONResponse(status_code=500, content={"detail": detail})


app.include_router(detection.router, prefix="/api/detection", tags=["detection"])
app.include_router(recognition.router, prefix="/api/recognition", tags=["recognition"])
app.include_router(tracking.router, prefix="/api/tracking", tags=["tracking"])
app.include_router(expressions.router, prefix="/api/expressions", tags=["expressions"])


@app.get("/health", summary="Health check")
def health_check() -> dict[str, str]:
    """Verifica se o servidor está ativo."""
    return {"status": "ok", "version": "1.0.0"}
