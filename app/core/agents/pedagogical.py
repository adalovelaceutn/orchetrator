"""
Cliente A2A para el Agente Pedagógico.
Responsabilidad: conducir la interacción con el alumno
(preguntas, explicaciones, feedback) hasta confirmar el aprendizaje.

Protocolo A2A: HTTP + JSON.
"""
from __future__ import annotations

from typing import Any

import httpx

from app.infrastructure.config import settings


class PedagogicalAgentClient:
    def __init__(self) -> None:
        self._base_url = settings.PEDAGOGICAL_AGENT_URL
        self._timeout = httpx.Timeout(settings.A2A_TIMEOUT_SECONDS)

    async def interact(
        self,
        student_id: str,
        student_profile: dict[str, Any],
        experience_design: dict[str, Any],
        didactic_resources: dict[str, Any],
        messages: list[dict[str, str]],
    ) -> dict[str, Any]:
        """
        Envía el contexto completo y el historial de mensajes al agente pedagógico.

        Respuesta esperada:
        {
            "status": "learning" | "complete",
            "response": str,      # Mensaje para el alumno
            "session_summary": dict | None   # Solo si status == "complete"
        }
        """
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/a2a/teach",
                json={
                    "student_id": student_id,
                    "student_profile": student_profile,
                    "experience_design": experience_design,
                    "didactic_resources": didactic_resources,
                    "messages": messages,
                },
            )
            response.raise_for_status()
            return response.json()
