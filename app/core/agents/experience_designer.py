"""
Cliente A2A para el Agente Diseñador de Experiencias de Aprendizaje.
Responsabilidad: diseñar una experiencia pedagógica personalizada
a partir del currículo, el perfil Kolb y el historial del alumno.

Protocolo A2A: HTTP + JSON.
"""
from __future__ import annotations

from typing import Any

import httpx

from app.infrastructure.config import settings


class ExperienceDesignerClient:
    def __init__(self) -> None:
        self._base_url = settings.EXPERIENCE_DESIGNER_URL
        self._timeout = httpx.Timeout(settings.A2A_TIMEOUT_SECONDS)

    async def design_experience(
        self,
        student_id: str,
        curriculum_info: dict[str, Any],
        student_profile: dict[str, Any],
        learning_history: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """
        Solicita el diseño de la experiencia de aprendizaje.

        Respuesta esperada:
        {
            "experience_id": str,
            "objectives": list[str],
            "activities": list[dict],
            "assessment_criteria": dict,
            "recommended_resources": list[str]
        }
        """
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/a2a/design",
                json={
                    "student_id": student_id,
                    "curriculum_info": curriculum_info,
                    "student_profile": student_profile,
                    "learning_history": learning_history,
                },
            )
            response.raise_for_status()
            return response.json()
