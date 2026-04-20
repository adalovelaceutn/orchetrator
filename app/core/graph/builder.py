"""
Construcción y compilación del grafo LangGraph del Orquestador.

Flujo principal:
    fetch_student_profile
        ├─ (sin perfil) → run_profiler_agent ─────→ fetch_curriculum
        └─ (con perfil) ──────────────────────────→ fetch_curriculum
                                                         │
                                                  run_experience_designer
                                                         │
                                                  run_resource_creator
                                                         │
                                              ┌── run_pedagogical_agent ──┐
                                              │   (loop hasta aprendizaje) │
                                              └───────────────────────────┘
                                                         │ (complete)
                                                  record_experience
                                                         │
                                                       END
"""
from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.core.graph.edges import (
    route_after_fetch_profile,
    route_after_profiling,
    route_after_teaching,
    route_on_error_or_next,
)
from app.core.graph.nodes import (
    fetch_curriculum,
    fetch_student_profile,
    handle_error,
    record_experience,
    run_experience_designer,
    run_pedagogical_agent,
    run_profiler_agent,
    run_resource_creator,
)
from app.core.graph.state import OrchestratorState


def build_orchestrator_graph():
    """
    Construye y compila el grafo LangGraph del orquestador.
    Retorna un CompiledGraph listo para invocar con ainvoke / astream.
    """
    graph = StateGraph(OrchestratorState)

    # ── Registrar nodos ──────────────────────────────────────────────────────
    graph.add_node("fetch_student_profile", fetch_student_profile)
    graph.add_node("run_profiler_agent", run_profiler_agent)
    graph.add_node("fetch_curriculum", fetch_curriculum)
    graph.add_node("run_experience_designer", run_experience_designer)
    graph.add_node("run_resource_creator", run_resource_creator)
    graph.add_node("run_pedagogical_agent", run_pedagogical_agent)
    graph.add_node("record_experience", record_experience)
    graph.add_node("handle_error", handle_error)

    # ── Punto de entrada ─────────────────────────────────────────────────────
    graph.set_entry_point("fetch_student_profile")

    # ── Aristas condicionales post fetch_student_profile ─────────────────────
    graph.add_conditional_edges(
        "fetch_student_profile",
        route_after_fetch_profile,
        {
            "run_profiler_agent": "run_profiler_agent",
            "fetch_curriculum": "fetch_curriculum",
            "handle_error": "handle_error",
        },
    )

    # ── Aristas condicionales post run_profiler_agent ─────────────────────────
    # El nodo perfilador puede necesitar múltiples rondas (gestionadas por la API).
    # Cuando profiling_complete=True, avanza al currículo; si hay error, termina.
    graph.add_conditional_edges(
        "run_profiler_agent",
        route_after_profiling,
        {
            "fetch_curriculum": "fetch_curriculum",
            "handle_error": "handle_error",
        },
    )

    # ── Flujo lineal con corte temprano por error ────────────────────────────
    graph.add_conditional_edges(
        "fetch_curriculum",
        lambda state: route_on_error_or_next(state, "run_experience_designer"),
        {
            "run_experience_designer": "run_experience_designer",
            "handle_error": "handle_error",
        },
    )
    graph.add_conditional_edges(
        "run_experience_designer",
        lambda state: route_on_error_or_next(state, "run_resource_creator"),
        {
            "run_resource_creator": "run_resource_creator",
            "handle_error": "handle_error",
        },
    )
    graph.add_conditional_edges(
        "run_resource_creator",
        lambda state: route_on_error_or_next(state, "run_pedagogical_agent"),
        {
            "run_pedagogical_agent": "run_pedagogical_agent",
            "handle_error": "handle_error",
        },
    )

    # ── Loop pedagógico ──────────────────────────────────────────────────────
    graph.add_conditional_edges(
        "run_pedagogical_agent",
        route_after_teaching,
        {
            "run_pedagogical_agent": "run_pedagogical_agent",  # continúa el loop
            "record_experience": "record_experience",
            "handle_error": "handle_error",
        },
    )

    # ── Finnales ─────────────────────────────────────────────────────────────
    graph.add_edge("record_experience", END)
    graph.add_edge("handle_error", END)

    return graph.compile()


# Instancia singleton del grafo compilado
orchestrator_graph = build_orchestrator_graph()
