"""
Configuración centralizada mediante variables de entorno.
Usa pydantic-settings para validación y tipado estricto.
"""
from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── LLM (Hugging Face Inference API) ──────────────────────────────────────
    HF_API_KEY: str
    HF_INFERENCE_URL: str = "https://api-inference.huggingface.co/models/mistralai/Mistral-7B-Instruct-v0.3"
    HF_MODEL_ID: str = "mistralai/Mistral-7B-Instruct-v0.3"

    # ── MCP Server ──────────────────────────────────────────────────────────
    MCP_SERVER_URL: str = "https://aged-mcp-server.onrender.com/sse"
    MCP_TIMEOUT_SECONDS: float = 30.0

    # ── Microservicios A2A ───────────────────────────────────────────────────
    PROFILER_AGENT_URL: str = "https://profiler-agent.onrender.com"
    EXPERIENCE_DESIGNER_URL: str = "http://localhost:8003"
    RESOURCE_CREATOR_URL: str = "http://localhost:8004"
    PEDAGOGICAL_AGENT_URL: str = "http://localhost:8005"

    # Timeout HTTP para llamadas A2A (en segundos)
    A2A_TIMEOUT_SECONDS: float = 120.0

    # ── API ──────────────────────────────────────────────────────────────────
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = False

    # ── CORS ─────────────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: list[str] = ["http://localhost:4200"]

    # ── Auth / Neon PostgreSQL ───────────────────────────────────────────────
    NEON_DATABASE_URL: str
    AUTH_USERS_TABLE: str = "usuario"
    AUTH_ID_COLUMN: str = "id"
    AUTH_USERNAME_COLUMN: str = "user_name"
    AUTH_PASSWORD_COLUMN: str = "password_hash"

    # ── Registro de alumnos ──────────────────────────────────────────────────
    STUDENTS_TABLE: str = "alumnos"
    STUDENT_ID_COLUMN: str = "id"
    STUDENT_USER_FK_COLUMN: str = "usuario_id"
    STUDENT_FIRST_NAME_COLUMN: str = "nombre"
    STUDENT_LAST_NAME_COLUMN: str = "apellido"
    STUDENT_DNI_COLUMN: str = "dni"
    STUDENT_BIRTH_DATE_COLUMN: str = "fecha_nacimiento"
    STUDENT_EMAIL_COLUMN: str = "email"
    STUDENT_ADDRESS_COLUMN: str = "domicilio"
    STUDENT_PHONE_COLUMN: str = "telefono"

    # ── JWT ───────────────────────────────────────────────────────────────────
    JWT_SECRET_KEY: str = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60

    # ── Revocación de JWT (persistente en Neon) ─────────────────────────────
    JWT_REVOKED_TABLE: str = "auth_revoked_tokens"
    JWT_REVOKED_JTI_COLUMN: str = "jti"
    JWT_REVOKED_USER_ID_COLUMN: str = "user_id"
    JWT_REVOKED_EXPIRES_AT_COLUMN: str = "expires_at"
    JWT_REVOKED_CREATED_AT_COLUMN: str = "created_at"

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret_key(cls, value: str) -> str:
        insecure_values = {
            "change-me",
            "change-me-in-production",
            "secret",
            "password",
            "jwt-secret",
        }
        if value.strip().lower() in insecure_values:
            raise ValueError("JWT_SECRET_KEY insegura. Usa un valor fuerte y unico.")
        return value


settings = Settings()
