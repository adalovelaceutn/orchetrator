"""
Esquemas Pydantic para los contratos de la API /chat.
"""
from __future__ import annotations

from datetime import date
from typing import Any
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    """
    Payload enviado por el frontend Angular al endpoint POST /chat.
    """
    student_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    # El frontend mantiene el historial y lo envía en cada turno
    history: list[ChatMessage] = Field(default_factory=list)


class ChatResponse(BaseModel):
    """
    Respuesta síncrona del orquestador al frontend.
    """
    student_id: str
    reply: str
    session_complete: bool = False
    current_step: str = ""
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LoginRequest(BaseModel):
    usuario: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class LoginResponse(BaseModel):
    authenticated: bool
    usuario: str | None = None
    user_id: str | None = None
    message: str
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None


class RegisterRequest(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    apellido: str = Field(..., min_length=1, max_length=100)
    dni: str = Field(..., min_length=1, max_length=20)
    fecha_nacimiento: date
    email: str = Field(..., min_length=3, max_length=150)
    domicilio: str | None = Field(default=None, max_length=255)
    telefono: str | None = Field(default=None, max_length=30)
    user_name: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=8, max_length=255)


class RegisterResponse(BaseModel):
    registered: bool
    alumno_id: str
    user_id: str
    user_name: str
    message: str
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None


class MeResponse(BaseModel):
    alumno_id: str
    user_id: str
    user_name: str
    nombre: str
    apellido: str
    dni: str
    fecha_nacimiento: date
    email: str
    domicilio: str | None = None
    telefono: str | None = None


class LogoutResponse(BaseModel):
    logged_out: bool
    message: str


class AuthenticatedUser(BaseModel):
    user_id: str
    user_name: str
