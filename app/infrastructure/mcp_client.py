"""
Cliente MCP para servidor remoto (SSE + JSON-RPC) con fallback REST legacy.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any
from urllib.parse import urljoin

import httpx

from app.infrastructure.config import settings


class MCPClient:
    """
    Cliente asíncrono para el servidor MCP.
    Soporta:
    - MCP sobre SSE + JSON-RPC (`/sse` + `/messages`)
    - REST legacy del entorno local (compatibilidad)
    """

    def __init__(self) -> None:
        self._base_url = settings.MCP_SERVER_URL
        self._timeout = httpx.Timeout(settings.MCP_TIMEOUT_SECONDS)
        self._uses_sse = "/sse" in self._base_url

    # ── Perfil del alumno ────────────────────────────────────────────────────

    async def get_student_profile(self, student_id: str) -> dict[str, Any]:
        """Recupera el perfil Kolb y metadatos del alumno."""
        if self._uses_sse:
            data = await self._call_tool("obtener_perfil_kolb", {"alumno_id": student_id})
            if isinstance(data, dict) and data.get("not_found"):
                return {"student_id": student_id, "profile_built": False}
            if isinstance(data, dict):
                return {"student_id": student_id, "profile_built": True, **data}
            return {"student_id": student_id, "profile_built": False}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(
                f"{self._base_url}/students/{student_id}/profile"
            )
            response.raise_for_status()
            return response.json()

    async def save_student_profile(
        self, student_id: str, profile: dict[str, Any]
    ) -> dict[str, Any]:
        """Persiste o actualiza el perfil Kolb del alumno."""
        if self._uses_sse:
            kolb = _extract_kolb_weights(profile)
            data = await self._call_tool(
                "actualizar_perfil_kolb",
                {
                    "alumno_id": student_id,
                    "activo": kolb["activo"],
                    "reflexivo": kolb["reflexivo"],
                    "teorico": kolb["teorico"],
                    "pragmatico": kolb["pragmatico"],
                    "evidencia_texto": profile.get("evidencia_texto"),
                    "origen": "orquestador",
                },
            )
            return data if isinstance(data, dict) else {"ok": True, "result": data}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.put(
                f"{self._base_url}/students/{student_id}/profile",
                json=profile,
            )
            response.raise_for_status()
            return response.json()

    # ── Historial de aprendizaje ─────────────────────────────────────────────

    async def get_learning_history(self, student_id: str) -> list[dict[str, Any]]:
        """Recupera el historial completo de sesiones de aprendizaje."""
        if self._uses_sse:
            data = await self._call_tool(
                "obtener_bitacora_sesion",
                {
                    "alumno_id": student_id,
                    "sesion_id": f"orchestrator-{student_id}",
                    "limit": 100,
                },
            )
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                # Algunos servidores devuelven `entries`, `registros` o payload plano.
                if isinstance(data.get("entries"), list):
                    return data["entries"]
                if isinstance(data.get("registros"), list):
                    return data["registros"]
                return [data]
            return []

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(
                f"{self._base_url}/students/{student_id}/history"
            )
            response.raise_for_status()
            return response.json()

    # ── Información curricular ───────────────────────────────────────────────

    async def get_next_curriculum(self, student_id: str) -> dict[str, Any]:
        """
        Recupera el próximo contenido curricular que el alumno está
        en condiciones de aprender según su progreso.
        """
        if self._uses_sse:
            nodes = await self._call_tool("listar_nodos", {})
            if isinstance(nodes, list) and nodes:
                return {
                    "student_id": student_id,
                    "next_topic": nodes[0],
                    "available_topics": nodes,
                }
            if isinstance(nodes, dict):
                return {
                    "student_id": student_id,
                    "next_topic": nodes,
                    "available_topics": [nodes],
                }
            return {"student_id": student_id, "next_topic": None, "available_topics": []}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(
                f"{self._base_url}/curriculum/next",
                params={"student_id": student_id},
            )
            response.raise_for_status()
            return response.json()

    # ── Registro de experiencia ──────────────────────────────────────────────

    async def save_session_record(
        self, student_id: str, record: dict[str, Any]
    ) -> dict[str, Any]:
        """Persiste el registro completo de la sesión de aprendizaje."""
        if self._uses_sse:
            payload = {
                "alumno_id": student_id,
                "sesion_id": f"orchestrator-{student_id}",
                "turn_index": int(record.get("messages_count", 0)),
                "timestamp": str(record.get("timestamp", "")),
                "actor": "orchestrator",
                "text": json.dumps(record, ensure_ascii=True),
                "target_concept": _extract_target_concept(record),
                "kolb_strategy": _extract_kolb_strategy(record),
                "scaffolding_level": 2,
                "detected_frustration": 0.0,
                "active_misconception": "none",
                "media_ref": None,
            }
            data = await self._call_tool("registrar_bitacora_sesion", payload)
            return data if isinstance(data, dict) else {"ok": True, "result": data}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/students/{student_id}/sessions",
                json=record,
            )
            response.raise_for_status()
            return response.json()

    # ── MCP SSE / JSON-RPC ─────────────────────────────────────────────────

    async def _call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        result = await self._jsonrpc_request(
            method="tools/call",
            params={"name": tool_name, "arguments": arguments},
        )
        return _parse_mcp_tool_result(result)

    async def _jsonrpc_request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream("GET", self._base_url) as stream:
                lines = stream.aiter_lines()
                message_url = await _wait_for_endpoint(lines, self._base_url)

                init_id = uuid.uuid4().int & 0x7FFFFFFF
                req_id = uuid.uuid4().int & 0x7FFFFFFF

                await client.post(
                    message_url,
                    json={
                        "jsonrpc": "2.0",
                        "id": init_id,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {},
                            "clientInfo": {"name": "orchestrator", "version": "0.1.0"},
                        },
                    },
                )

                await client.post(
                    message_url,
                    json={
                        "jsonrpc": "2.0",
                        "method": "notifications/initialized",
                        "params": {},
                    },
                )

                await client.post(
                    message_url,
                    json={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "method": method,
                        "params": params,
                    },
                )

                # Ignora respuesta de initialize y espera la del request principal.
                await _wait_for_jsonrpc_response(lines, init_id)
                return await _wait_for_jsonrpc_response(lines, req_id)


async def _wait_for_endpoint(
    lines: Any,
    base_sse_url: str,
) -> str:
    event_type = ""
    data_parts: list[str] = []

    while True:
        line = await _next_line(lines)
        if line is None:
            raise RuntimeError("No se pudo abrir sesión SSE con MCP.")

        if line.startswith("event:"):
            event_type = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_parts.append(line.split(":", 1)[1].strip())
        elif not line.strip():
            if event_type == "endpoint" and data_parts:
                endpoint = "\n".join(data_parts).strip()
                return urljoin(base_sse_url, endpoint)
            event_type = ""
            data_parts = []


async def _wait_for_jsonrpc_response(lines: Any, req_id: int) -> dict[str, Any]:
    event_type = ""
    data_parts: list[str] = []

    while True:
        line = await _next_line(lines)
        if line is None:
            raise RuntimeError("Conexión SSE finalizada antes de recibir respuesta JSON-RPC.")

        if line.startswith("event:"):
            event_type = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_parts.append(line.split(":", 1)[1].strip())
        elif not line.strip():
            if event_type == "message" and data_parts:
                payload = "\n".join(data_parts).strip()
                parsed = json.loads(payload)
                if parsed.get("id") != req_id:
                    event_type = ""
                    data_parts = []
                    continue

                if "error" in parsed:
                    raise RuntimeError(f"MCP JSON-RPC error: {parsed['error']}")

                return parsed.get("result", {})

            event_type = ""
            data_parts = []


async def _next_line(lines: Any) -> str | None:
    try:
        return await asyncio.wait_for(lines.__anext__(), timeout=settings.MCP_TIMEOUT_SECONDS)
    except (StopAsyncIteration, asyncio.TimeoutError):
        return None


def _parse_mcp_tool_result(result: dict[str, Any]) -> Any:
    if result.get("isError"):
        raise RuntimeError(f"MCP tool error: {result}")

    content = result.get("content", [])
    text_chunks: list[str] = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            text = item.get("text", "")
            if text:
                text_chunks.append(str(text))

    if not text_chunks:
        return result

    if len(text_chunks) == 1:
        return _parse_json_if_possible(text_chunks[0])

    return [_parse_json_if_possible(text) for text in text_chunks]


def _parse_json_if_possible(value: str) -> Any:
    value = value.strip()
    try:
        return json.loads(value)
    except Exception:
        return value


def _extract_kolb_weights(profile: dict[str, Any]) -> dict[str, float]:
    defaults = {
        "activo": 0.25,
        "reflexivo": 0.25,
        "teorico": 0.25,
        "pragmatico": 0.25,
    }

    if not isinstance(profile, dict):
        return defaults

    if all(k in profile for k in defaults):
        return {k: float(profile.get(k, defaults[k])) for k in defaults}

    kolb = profile.get("kolb")
    if isinstance(kolb, dict):
        return {k: float(kolb.get(k, defaults[k])) for k in defaults}

    return defaults


def _extract_target_concept(record: dict[str, Any]) -> str:
    curriculum = record.get("curriculum_info") or {}
    if isinstance(curriculum, dict):
        for key in ("nodo_id", "id", "titulo", "title"):
            value = curriculum.get(key)
            if value:
                return str(value)
    return "desconocido"


def _extract_kolb_strategy(record: dict[str, Any]) -> str:
    design = record.get("experience_design") or {}
    if isinstance(design, dict):
        value = design.get("kolb_strategy") or design.get("strategy")
        if value:
            return str(value)
    return "balanceado"
