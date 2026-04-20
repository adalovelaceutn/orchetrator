"""
Cliente A2A para el Agente Creador de Recursos Didácticos.
Responsabilidad: generar o localizar los recursos necesarios
(imágenes, diagramas, esquemas, ejercicios) para la experiencia.

Protocolo A2A: HTTP + JSON.
"""
from __future__ import annotations

from typing import Any

import httpx

from app.infrastructure.config import settings


class ResourceCreatorClient:
    def __init__(self) -> None:
        self._base_url = settings.RESOURCE_CREATOR_URL
        self._timeout = httpx.Timeout(settings.A2A_TIMEOUT_SECONDS)

    async def create_resources(
        self,
        student_id: str,
        experience_design: dict[str, Any],
        student_profile: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Solicita la creación / recuperación de recursos didácticos.

        Respuesta esperada:
        {
            "resources": [
                {
                    "type": "image" | "diagram" | "schema" | "exercise" | "url",
                    "title": str,
                    "content": str | None,   # base64 o texto
                    "url": str | None
                }
            ]
        }
        """
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/a2a/resources",
                json={
                    "student_id": student_id,
                    "experience_design": experience_design,
                    "student_profile": student_profile,
                },
            )
            response.raise_for_status()
            return response.json()
