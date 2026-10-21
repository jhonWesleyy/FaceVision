"""Aplicação principal do FaceVision Backend."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import detection, expressions, recognition, tracking

app = FastAPI(
    title="FaceVision API",
    description="API de reconhecimento facial em tempo real.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(detection.router, prefix="/api/detection", tags=["detection"])
app.include_router(recognition.router, prefix="/api/recognition", tags=["recognition"])
app.include_router(tracking.router, prefix="/api/tracking", tags=["tracking"])
app.include_router(expressions.router, prefix="/api/expressions", tags=["expressions"])


@app.get("/health", summary="Health check")
def health_check() -> dict[str, str]:
    """Verifica se o servidor está ativo."""
    return {"status": "ok", "version": "1.0.0"}
