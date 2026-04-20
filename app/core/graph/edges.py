"""
Lógica de routing (aristas condicionales) del grafo LangGraph.
"""
from __future__ import annotations

from app.core.graph.state import OrchestratorState


def route_after_fetch_profile(state: OrchestratorState) -> str:
    """
    Tras recuperar el perfil del alumno desde MCP:
    - Si NO tiene perfil construido → ir al agente perfilador.
    - Si YA tiene perfil → continuar con la recuperación curricular.
    """
    if not state.get("profile_built"):
        return "run_profiler_agent"
    return "fetch_curriculum"


def route_after_profiling(state: OrchestratorState) -> str:
    """
    Tras la interacción con el agente perfilador:
    - Si hubo error → terminar con error.
    - Si completó → continuar con currículum.
    """
    if state.get("error"):
        return "handle_error"
    return "fetch_curriculum"


def route_on_error_or_next(state: OrchestratorState, next_node: str) -> str:
    """
    Ruta genérica para nodos lineales:
    - Si hubo error, desviar a handle_error.
    - Si no, continuar al siguiente nodo esperado.
    """
    if state.get("error"):
        return "handle_error"
    return next_node


def route_after_teaching(state: OrchestratorState) -> str:
    """
    Tras la interacción pedagógica:
    - Si el alumno completó la sesión → registrar experiencia.
    - Si continúa → seguir en el mismo nodo (loop gestionado externamente).
    """
    if state.get("error"):
        return "handle_error"
    if state.get("session_complete"):
        return "record_experience"
    return "run_pedagogical_agent"


def route_after_error(state: OrchestratorState) -> str:
    """Terminal de error — siempre termina el grafo."""
    return "__end__"
