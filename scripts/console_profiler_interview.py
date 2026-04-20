#!/usr/bin/env python3
"""
Prueba de consola para ejecutar la entrevista del profiler y recuperar
el perfil Kolb desde el servidor MCP.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _ensure_required_env() -> None:
    # El proyecto exige HF_API_KEY en settings aunque esta prueba no use LLM.
    os.environ.setdefault("HF_API_KEY", "dummy")


async def _run_interview(student_id: str, first_payload: str) -> None:
    from app.core.agents.profiler import ProfilerAgentClient
    from app.infrastructure.mcp_client import MCPClient

    profiler = ProfilerAgentClient()
    mcp = MCPClient()

    messages: list[dict[str, str]] = [{"role": "user", "content": first_payload}]

    print("\nIniciando entrevista del profiler...\n")

    while True:
        result = await profiler.start_profiling(student_id=student_id, messages=messages)

        status = result.get("status", "in_progress")
        agent_text = (result.get("next_message") or "").strip()

        if agent_text:
            print("Agente:")
            print(agent_text)
            print()

        if status == "complete":
            print("Entrevista finalizada. Recuperando perfil Kolb desde MCP...\n")

            profile = result.get("profile")
            if isinstance(profile, dict):
                await mcp.save_student_profile(student_id, profile)

            profile_from_mcp = await mcp.get_student_profile(student_id)
            print("Perfil Kolb:")
            print(json.dumps(profile_from_mcp, ensure_ascii=True, indent=2))
            return

        user_text = input("Tu respuesta (o 'salir'): ").strip()
        if not user_text:
            print("Ingresa una respuesta valida.\n")
            continue

        if user_text.lower() in {"salir", "exit", "quit"}:
            print("Entrevista cancelada por el usuario.")
            return

        messages.append({"role": "user", "content": user_text})


def main() -> int:
    _ensure_required_env()

    student_id = input("Student ID: ").strip()
    if not student_id:
        print("Student ID es obligatorio.")
        return 1

    nombre = input("Nombre: ").strip() or student_id
    apellido = input("Apellido: ").strip() or "Alumno"
    first_payload = json.dumps(
        {"id": student_id, "nombre": nombre, "apellido": apellido},
        ensure_ascii=True,
    )

    try:
        asyncio.run(_run_interview(student_id, first_payload))
        return 0
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")
        return 130
    except Exception as exc:
        print(f"Error durante la prueba: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
