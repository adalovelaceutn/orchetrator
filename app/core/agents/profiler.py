"""
Cliente A2A para el Agente Perfilador.
Responsabilidad: construir y actualizar el perfil Kolb del alumno
mediante una entrevista conversacional.

Protocolo A2A: HTTP + JSON.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from app.infrastructure.config import settings


class ProfilerAgentClient:
    """
    Envía al agente perfilador el student_id y el historial de mensajes
    de la entrevista. El agente devuelve el perfil actualizado o la
    siguiente pregunta a formular al alumno.
    """

    def __init__(self) -> None:
        self._base_url = settings.PROFILER_AGENT_URL
        self._timeout = httpx.Timeout(settings.A2A_TIMEOUT_SECONDS)
        # Memoria ligera por proceso para mantener continuidad A2A.
        self._sessions: dict[str, dict[str, str]] = {}

    async def start_profiling(
        self,
        student_id: str,
        messages: list[dict[str, str]],
    ) -> dict[str, Any]:
        """
        Inicia o continúa la sesión de perfilado.

        Respuesta esperada:
        {
            "status": "in_progress" | "complete",
            "next_message": str | None,   # Si in_progress
            "profile": dict | None        # Si complete
        }
        """
        # Compatibilidad backward: si existe REST legacy, se usa primero.
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/a2a/profile",
                json={
                    "student_id": student_id,
                    "messages": messages,
                },
            )
            if response.status_code != 404:
                response.raise_for_status()
                return response.json()

        return await self._start_profiling_jsonrpc(student_id, messages)

    async def _start_profiling_jsonrpc(
        self,
        student_id: str,
        messages: list[dict[str, str]],
    ) -> dict[str, Any]:
        """Invoca al agente A2A por JSON-RPC `message/send` (Render)."""
        user_text = _extract_last_user_message(messages)
        if not user_text:
            # Primer contacto sugerido por el agent-card (registro básico del alumno).
            user_text = json.dumps({"id": student_id, "nombre": student_id})

        message: dict[str, Any] = {
            "messageId": f"msg-{uuid.uuid4().hex}",
            "role": "user",
            "parts": [{"text": user_text}],
        }

        session = self._sessions.get(student_id)
        if session:
            message["contextId"] = session["contextId"]
            message["taskId"] = session["taskId"]

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "message/send",
            "params": {"message": message},
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(f"{self._base_url}/", json=payload)
            response.raise_for_status()
            data = response.json()

        if "error" in data:
            raise RuntimeError(f"Profiler JSON-RPC error: {data['error']}")

        result = data.get("result", {})
        context_id = result.get("contextId")
        task_id = result.get("id")
        if context_id and task_id:
            self._sessions[student_id] = {"contextId": context_id, "taskId": task_id}

        status = result.get("status", {})
        state = status.get("state", "input-required")
        next_message = _extract_status_text(status)

        if state in {"completed", "complete", "done"}:
            # El agente remoto persiste en MCP; el perfil puede recuperarse luego.
            return {
                "status": "complete",
                "next_message": next_message,
                "profile": None,
            }

        return {
            "status": "in_progress",
            "next_message": next_message,
            "profile": None,
        }


def _extract_last_user_message(messages: list[dict[str, str]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user" and msg.get("content"):
            return str(msg["content"])
    return ""


def _extract_status_text(status: dict[str, Any]) -> str:
    message = status.get("message", {})
    parts = message.get("parts", [])
    for part in parts:
        text = part.get("text")
        if text:
            return str(text)
    return ""
