"""
Script de arranque del servidor Uvicorn.
Ejecutar: python run.py
"""
import uvicorn
from app.infrastructure.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.DEBUG,
        log_level="debug" if settings.DEBUG else "info",
    )
