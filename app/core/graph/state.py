"""
Estado compartido del grafo LangGraph del orquestador.
Cada campo es inmutable entre nodos; LangGraph aplica reducers.
"""
from __future__ import annotations

from typing import Annotated, Any
from typing_extensions import TypedDict

from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage


class OrchestratorState(TypedDict):
    # ── Identificación ──────────────────────────────────────────────────────
    student_id: str

    # ── Datos recuperados del servidor MCP ──────────────────────────────────
    student_profile: dict[str, Any] | None          # Perfil Kolb + datos
    learning_history: list[dict[str, Any]]          # Historial de sesiones
    curriculum_info: dict[str, Any] | None          # Contenido curricular siguiente

    # ── Flags de control de flujo ────────────────────────────────────────────
    profile_built: bool                             # ¿El alumno ya tiene perfil?
    profiling_complete: bool                        # ¿El agente perfilador terminó?

    # ── Resultados de agentes especializados ────────────────────────────────
    experience_design: dict[str, Any] | None        # Diseño de experiencia de aprendizaje
    didactic_resources: dict[str, Any] | None       # Recursos didácticos generados

    # ── Conversación con el alumno (canal pedagógico) ────────────────────────
    messages: Annotated[list[BaseMessage], add_messages]
    session_complete: bool                          # ¿El alumno aprendió?

    # ── Registro final de experiencia ────────────────────────────────────────
    session_record: dict[str, Any] | None           # Registro guardado en MCP

    # ── Metadata de sesión ───────────────────────────────────────────────────
    error: str | None                               # Último error controlado
    current_step: str                               # Nombre del nodo en ejecución
