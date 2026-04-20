"""
Endpoint POST /chat — punto de entrada del frontend Angular.

Cada llamada representa un turno conversacional. El estado del grafo
LangGraph se reconstruye a partir del historial enviado por el cliente.
"""
from __future__ import annotations

import logging

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError
from langchain_core.messages import AIMessage, HumanMessage

from app.api.dependencies import get_bearer_credentials, get_current_user
from app.api.schemas import AuthenticatedUser, ChatRequest, ChatResponse, LoginRequest, LoginResponse, LogoutResponse, MeResponse, RegisterRequest, RegisterResponse
from app.core.graph.builder import orchestrator_graph
from app.core.graph.state import OrchestratorState
from app.infrastructure.auth_repository import auth_repository
from app.infrastructure.security import create_access_token, get_token_revocation_data, verify_password
from app.infrastructure.token_revocation_repository import token_revocation_repository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])
auth_router = APIRouter(tags=["auth"])


@router.post(
    "",
    response_model=ChatResponse,
    summary="Turno conversacional con el orquestador de matemáticas",
)
async def chat(
    request: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ChatResponse:
    """
    Recibe un mensaje del alumno, lo procesa a través del grafo LangGraph
    y retorna la respuesta del sistema.

    El frontend es responsable de mantener y reenviar el historial completo
    en cada turno (arquitectura stateless del backend).
    """
    logger.info(
        "[/chat] auth_user=%s student_id=%s message_len=%d",
        current_user.user_id,
        request.student_id,
        len(request.message),
    )

    # Reconstruir historial de mensajes para el estado del grafo
    history_messages = [
        HumanMessage(content=m.content) if m.role == "user"
        else AIMessage(content=m.content)
        for m in request.history
    ]
    # Agregar el mensaje actual del alumno
    history_messages.append(HumanMessage(content=request.message))

    # Estado inicial para esta invocación
    initial_state: OrchestratorState = {
        "student_id": request.student_id,
        "student_profile": None,
        "learning_history": [],
        "curriculum_info": None,
        "profile_built": False,
        "profiling_complete": False,
        "experience_design": None,
        "didactic_resources": None,
        "messages": history_messages,
        "session_complete": False,
        "session_record": None,
        "error": None,
        "current_step": "",
    }

    try:
        final_state: OrchestratorState = await orchestrator_graph.ainvoke(initial_state)
    except Exception as exc:
        logger.exception("[/chat] Error en la ejecución del grafo: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error interno del orquestador: {exc}",
        ) from exc

    # Extraer la última respuesta del agente
    reply = _extract_last_ai_message(final_state.get("messages", []))

    return ChatResponse(
        student_id=request.student_id,
        reply=reply,
        session_complete=final_state.get("session_complete", False),
        current_step=final_state.get("current_step", ""),
        error=final_state.get("error"),
        metadata={
            "profile_built": final_state.get("profile_built", False),
            "session_record": final_state.get("session_record"),
        },
    )


@auth_router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registra un nuevo alumno en Neon PostgreSQL",
)
async def register(request: RegisterRequest) -> RegisterResponse:
    logger.info("[/register] alta de alumno user_name=%s dni=%s", request.user_name, request.dni)

    try:
        created = await auth_repository.register_student(request.model_dump())
    except asyncpg.UniqueViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_build_register_conflict_message(exc),
        ) from exc
    except Exception as exc:
        logger.exception("[/register] Error registrando alumno: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No fue posible registrar el alumno en este momento.",
        ) from exc

    access_token, expires_in = create_access_token(
        subject=created["user_id"],
        extra_claims={"user_name": created["user_name"]},
    )

    return RegisterResponse(
        registered=True,
        alumno_id=created["student_id"],
        user_id=created["user_id"],
        user_name=created["user_name"],
        message="Alumno registrado exitosamente.",
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


@auth_router.get(
    "/me",
    response_model=MeResponse,
    summary="Retorna el alumno autenticado a partir del JWT",
)
async def me(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> MeResponse:
    logger.info("[/me] consulta de sesion user_id=%s", current_user.user_id)

    try:
        student = await auth_repository.get_student_by_user_id(current_user.user_id)
    except Exception as exc:
        logger.exception("[/me] Error recuperando alumno autenticado: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No fue posible recuperar la sesion del alumno.",
        ) from exc

    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe un alumno asociado al usuario autenticado.",
        )

    return MeResponse(
        alumno_id=student["student_id"],
        user_id=student["user_id"],
        user_name=student["user_name"],
        nombre=student["nombre"],
        apellido=student["apellido"],
        dni=student["dni"],
        fecha_nacimiento=student["fecha_nacimiento"],
        email=student["email"],
        domicilio=student["domicilio"],
        telefono=student["telefono"],
    )


@auth_router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Cierra sesion revocando el token actual",
)
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(get_bearer_credentials),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> LogoutResponse:
    logger.info("[/logout] cierre de sesion user_id=%s", current_user.user_id)

    try:
        jti, user_id, expires_at = get_token_revocation_data(credentials.credentials)
        await token_revocation_repository.revoke_token(
            jti=jti,
            user_id=user_id,
            expires_at=expires_at,
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido, expirado o revocado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return LogoutResponse(
        logged_out=True,
        message="Sesion cerrada correctamente.",
    )


@auth_router.post(
    "/login",
    response_model=LoginResponse,
    summary="Autentica usuario y password contra Neon PostgreSQL",
)
async def login(request: LoginRequest) -> LoginResponse:
    logger.info("[/login] intento de autenticacion usuario=%s", request.usuario)

    try:
        user = await auth_repository.get_user_for_login(request.usuario)
    except Exception as exc:
        logger.exception("[/login] Error consultando Neon PostgreSQL: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No fue posible validar las credenciales en este momento.",
        ) from exc

    if user is None or not verify_password(request.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales invalidas.",
        )

    access_token, expires_in = create_access_token(
        subject=user["user_id"],
        extra_claims={"user_name": user["usuario"]},
    )

    return LoginResponse(
        authenticated=True,
        usuario=user["usuario"],
        user_id=user["user_id"],
        message="Login exitoso.",
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


def _extract_last_ai_message(messages: list) -> str:
    """Retorna el contenido del último AIMessage en la lista."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            return msg.content
    return ""


def _build_register_conflict_message(exc: asyncpg.UniqueViolationError) -> str:
    detail = str(exc).lower()
    if "dni" in detail:
        return "Ya existe un alumno registrado con ese DNI."
    if "email" in detail:
        return "Ya existe un alumno registrado con ese email."
    if "user_name" in detail or "username" in detail:
        return "Ese nombre de usuario ya esta en uso."
    return "Ya existe un registro con los datos unicos enviados."
