"""
Punto de entrada de la aplicación FastAPI.
Configura CORS para el frontend Angular y registra los routers.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth_router, router as chat_router
from app.infrastructure.auth_repository import auth_repository
from app.infrastructure.config import settings
from app.infrastructure.token_revocation_repository import token_revocation_repository

# ── Logging básico ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ── Aplicación ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="Orquestador de Matemáticas",
    description=(
        "Agente orquestador LangGraph que coordina la enseñanza personalizada "
        "de matemáticas. Interactúa con un servidor MCP (datos curriculares y "
        "perfil del alumno) y con agentes especializados vía protocolo A2A."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS para Angular ────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Rutas ────────────────────────────────────────────────────────────────────
app.include_router(chat_router)
app.include_router(auth_router)


@app.get("/health", tags=["monitoring"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.on_event("startup")
async def startup_event() -> None:
    await token_revocation_repository.initialize()
    await token_revocation_repository.cleanup_expired()


@app.on_event("shutdown")
async def shutdown_event() -> None:
    await auth_repository.close()
    await token_revocation_repository.close()
