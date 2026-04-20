"""
Nodos del grafo LangGraph del Orquestador.
Cada función recibe el estado inmutable y retorna un dict con los campos actualizados.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from app.core.agents.experience_designer import ExperienceDesignerClient
from app.core.agents.pedagogical import PedagogicalAgentClient
from app.core.agents.profiler import ProfilerAgentClient
from app.core.agents.resource_creator import ResourceCreatorClient
from app.core.graph.state import OrchestratorState
from app.infrastructure.mcp_client import MCPClient

logger = logging.getLogger(__name__)

# ── Instancias de clientes (singleton ligero) ────────────────────────────────
_mcp = MCPClient()
_profiler = ProfilerAgentClient()
_designer = ExperienceDesignerClient()
_resources = ResourceCreatorClient()
_pedagogy = PedagogicalAgentClient()


# ────────────────────────────────────────────────────────────────────────────
# NODE 1: Recuperar perfil del alumno desde MCP
# ────────────────────────────────────────────────────────────────────────────
async def fetch_student_profile(state: OrchestratorState) -> dict[str, Any]:
    """
    Consulta el servidor MCP para obtener el perfil del alumno.
    Determina si el perfil Kolb está construido o no.
    """
    logger.info("[fetch_student_profile] student_id=%s", state["student_id"])
    try:
        profile = await _mcp.get_student_profile(state["student_id"])
        profile_built: bool = profile.get("profile_built", False)
        return {
            "student_profile": profile,
            "profile_built": profile_built,
            "current_step": "fetch_student_profile",
            "error": None,
        }
    except Exception as exc:
        logger.exception("[fetch_student_profile] Error: %s", exc)
        return {"error": str(exc), "current_step": "fetch_student_profile"}


# ────────────────────────────────────────────────────────────────────────────
# NODE 2: Agente Perfilador (entrevista Kolb)
# ────────────────────────────────────────────────────────────────────────────
async def run_profiler_agent(state: OrchestratorState) -> dict[str, Any]:
    """
    Delega al agente perfilador la entrevista Kolb.
    Itera hasta que el agente indique que el perfil quedó construido.
    El nodo retorna el siguiente mensaje para el alumno o cierra el loop.
    """
    logger.info("[run_profiler_agent] student_id=%s", state["student_id"])
    try:
        serialized_messages = _serialize_messages(state.get("messages", []))
        result = await _profiler.start_profiling(
            student_id=state["student_id"],
            messages=serialized_messages,
        )

        updates: dict[str, Any] = {"current_step": "run_profiler_agent", "error": None}

        if result["status"] == "complete":
            # El agente remoto puede persistir perfil directamente en MCP.
            profile = result.get("profile")
            if profile:
                await _mcp.save_student_profile(state["student_id"], profile)
            else:
                profile = await _mcp.get_student_profile(state["student_id"])
            updates["student_profile"] = profile
            updates["profile_built"] = True
            updates["profiling_complete"] = True
            final_message = result.get("next_message") or "Perfil Kolb construido exitosamente."
            updates["messages"] = [AIMessage(content=final_message)]
        else:
            # Continuar entrevista: emitir pregunta al alumno
            next_msg = result.get("next_message", "")
            updates["messages"] = [AIMessage(content=next_msg)]
            updates["profiling_complete"] = False

        return updates
    except Exception as exc:
        logger.exception("[run_profiler_agent] Error: %s", exc)
        return {"error": str(exc), "current_step": "run_profiler_agent"}


# ────────────────────────────────────────────────────────────────────────────
# NODE 3: Recuperar información curricular desde MCP
# ────────────────────────────────────────────────────────────────────────────
async def fetch_curriculum(state: OrchestratorState) -> dict[str, Any]:
    """
    Recupera el próximo contenido curricular y el historial de aprendizaje.
    """
    logger.info("[fetch_curriculum] student_id=%s", state["student_id"])
    try:
        curriculum, history = await _parallel_fetch_curriculum_and_history(
            state["student_id"]
        )
        return {
            "curriculum_info": curriculum,
            "learning_history": history,
            "current_step": "fetch_curriculum",
            "error": None,
        }
    except Exception as exc:
        logger.exception("[fetch_curriculum] Error: %s", exc)
        return {"error": str(exc), "current_step": "fetch_curriculum"}


async def _parallel_fetch_curriculum_and_history(
    student_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Ejecuta ambas llamadas MCP en paralelo con asyncio.gather."""
    import asyncio

    curriculum, history = await asyncio.gather(
        _mcp.get_next_curriculum(student_id),
        _mcp.get_learning_history(student_id),
    )
    return curriculum, history


# ────────────────────────────────────────────────────────────────────────────
# NODE 4: Agente Diseñador de Experiencias
# ────────────────────────────────────────────────────────────────────────────
async def run_experience_designer(state: OrchestratorState) -> dict[str, Any]:
    """
    Invoca al agente diseñador con el currículo, perfil e historial.
    """
    logger.info("[run_experience_designer] student_id=%s", state["student_id"])
    try:
        design = await _designer.design_experience(
            student_id=state["student_id"],
            curriculum_info=state["curriculum_info"],
            student_profile=state["student_profile"],
            learning_history=state["learning_history"],
        )
        return {
            "experience_design": design,
            "current_step": "run_experience_designer",
            "error": None,
        }
    except Exception as exc:
        logger.exception("[run_experience_designer] Error: %s", exc)
        return {"error": str(exc), "current_step": "run_experience_designer"}


# ────────────────────────────────────────────────────────────────────────────
# NODE 5: Agente Creador de Recursos Didácticos
# ────────────────────────────────────────────────────────────────────────────
async def run_resource_creator(state: OrchestratorState) -> dict[str, Any]:
    """
    Solicita al agente creador los recursos necesarios para la experiencia.
    """
    logger.info("[run_resource_creator] student_id=%s", state["student_id"])
    try:
        resources = await _resources.create_resources(
            student_id=state["student_id"],
            experience_design=state["experience_design"],
            student_profile=state["student_profile"],
        )
        return {
            "didactic_resources": resources,
            "current_step": "run_resource_creator",
            "error": None,
        }
    except Exception as exc:
        logger.exception("[run_resource_creator] Error: %s", exc)
        return {"error": str(exc), "current_step": "run_resource_creator"}


# ────────────────────────────────────────────────────────────────────────────
# NODE 6: Agente Pedagógico (interacción con el alumno)
# ────────────────────────────────────────────────────────────────────────────
async def run_pedagogical_agent(state: OrchestratorState) -> dict[str, Any]:
    """
    Delega al agente pedagógico la interacción con el alumno.
    Retorna el siguiente mensaje y si la sesión se completó.
    """
    logger.info("[run_pedagogical_agent] student_id=%s", state["student_id"])
    try:
        serialized_messages = _serialize_messages(state.get("messages", []))
        result = await _pedagogy.interact(
            student_id=state["student_id"],
            student_profile=state["student_profile"],
            experience_design=state["experience_design"],
            didactic_resources=state["didactic_resources"],
            messages=serialized_messages,
        )

        updates: dict[str, Any] = {
            "current_step": "run_pedagogical_agent",
            "error": None,
            "messages": [AIMessage(content=result["response"])],
        }

        if result["status"] == "complete":
            updates["session_complete"] = True
            # Guardar resumen de sesión para el registro
            updates["experience_design"] = {
                **state.get("experience_design", {}),
                "_session_summary": result.get("session_summary", {}),
            }
        else:
            updates["session_complete"] = False

        return updates
    except Exception as exc:
        logger.exception("[run_pedagogical_agent] Error: %s", exc)
        return {"error": str(exc), "current_step": "run_pedagogical_agent"}


# ────────────────────────────────────────────────────────────────────────────
# NODE 7: Registrar la experiencia en MCP
# ────────────────────────────────────────────────────────────────────────────
async def record_experience(state: OrchestratorState) -> dict[str, Any]:
    """
    Construye y persiste el registro completo de la sesión en el servidor MCP.
    """
    logger.info("[record_experience] student_id=%s", state["student_id"])
    try:
        record = {
            "student_id": state["student_id"],
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "curriculum_info": state.get("curriculum_info"),
            "experience_design": state.get("experience_design"),
            "didactic_resources": state.get("didactic_resources"),
            "messages_count": len(state.get("messages", [])),
            "session_complete": state.get("session_complete", False),
        }
        saved = await _mcp.save_session_record(state["student_id"], record)
        return {
            "session_record": saved,
            "current_step": "record_experience",
            "error": None,
        }
    except Exception as exc:
        logger.exception("[record_experience] Error: %s", exc)
        return {"error": str(exc), "current_step": "record_experience"}


# ────────────────────────────────────────────────────────────────────────────
# NODE: Manejo de error terminal
# ────────────────────────────────────────────────────────────────────────────
async def handle_error(state: OrchestratorState) -> dict[str, Any]:
    """Nodo terminal que escribe el error en el historial de mensajes."""
    error_msg = state.get("error", "Error desconocido en el orquestador.")
    logger.error("[handle_error] %s", error_msg)
    return {
        "messages": [AIMessage(content=f"Lo siento, ocurrió un error: {error_msg}")],
        "current_step": "handle_error",
    }


# ────────────────────────────────────────────────────────────────────────────
# Utilidades internas
# ────────────────────────────────────────────────────────────────────────────
def _serialize_messages(messages: list) -> list[dict[str, str]]:
    """Convierte BaseMessage a dicts role/content para los agentes A2A."""
    serialized = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            serialized.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            serialized.append({"role": "assistant", "content": msg.content})
        elif isinstance(msg, dict):
            serialized.append(msg)
    return serialized
