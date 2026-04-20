"""
Repositorio de autenticacion contra PostgreSQL (Neon).
"""
from __future__ import annotations

import re
from typing import Any

import asyncpg

from app.infrastructure.config import settings
from app.infrastructure.security import hash_password

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class AuthRepository:
    """Acceso a usuarios para login desde la API."""

    def __init__(self) -> None:
        self._pool: asyncpg.Pool | None = None

        # Validar identificadores SQL para evitar inyeccion al interpolar nombres.
        self._users_table = self._safe_identifier(settings.AUTH_USERS_TABLE)
        self._id_column = self._safe_identifier(settings.AUTH_ID_COLUMN)
        self._username_column = self._safe_identifier(settings.AUTH_USERNAME_COLUMN)
        self._password_column = self._safe_identifier(settings.AUTH_PASSWORD_COLUMN)
        self._students_table = self._safe_identifier(settings.STUDENTS_TABLE)
        self._student_id_column = self._safe_identifier(settings.STUDENT_ID_COLUMN)
        self._student_user_fk_column = self._safe_identifier(settings.STUDENT_USER_FK_COLUMN)
        self._student_first_name_column = self._safe_identifier(settings.STUDENT_FIRST_NAME_COLUMN)
        self._student_last_name_column = self._safe_identifier(settings.STUDENT_LAST_NAME_COLUMN)
        self._student_dni_column = self._safe_identifier(settings.STUDENT_DNI_COLUMN)
        self._student_birth_date_column = self._safe_identifier(settings.STUDENT_BIRTH_DATE_COLUMN)
        self._student_email_column = self._safe_identifier(settings.STUDENT_EMAIL_COLUMN)
        self._student_address_column = self._safe_identifier(settings.STUDENT_ADDRESS_COLUMN)
        self._student_phone_column = self._safe_identifier(settings.STUDENT_PHONE_COLUMN)

    @staticmethod
    def _safe_identifier(identifier: str) -> str:
        if not _IDENTIFIER_RE.match(identifier):
            raise ValueError(f"Identificador SQL invalido: {identifier}")
        return identifier

    async def _get_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(
                dsn=settings.NEON_DATABASE_URL,
                min_size=1,
                max_size=5,
                command_timeout=15,
            )
        return self._pool

    async def get_user_for_login(self, usuario: str) -> dict[str, Any] | None:
        pool = await self._get_pool()
        query = (
            f"SELECT {self._id_column} AS user_id, {self._username_column} AS usuario, "
            f"{self._password_column} AS password_hash "
            f"FROM {self._users_table} "
            f"WHERE {self._username_column} = $1 "
            "LIMIT 1"
        )
        async with pool.acquire() as conn:
            row = await conn.fetchrow(query, usuario)

        if row is None:
            return None

        return {
            "user_id": str(row["user_id"]),
            "usuario": str(row["usuario"]),
            "password_hash": str(row["password_hash"]),
        }

    async def register_student(self, payload: dict[str, Any]) -> dict[str, Any]:
        pool = await self._get_pool()
        user_query = (
            f"INSERT INTO {self._users_table} "
            f"({self._username_column}, {self._password_column}) "
            f"VALUES ($1, $2) "
            f"RETURNING {self._id_column} AS user_id, {self._username_column} AS user_name"
        )
        student_query = (
            f"INSERT INTO {self._students_table} ("
            f"{self._student_user_fk_column}, "
            f"{self._student_first_name_column}, "
            f"{self._student_last_name_column}, "
            f"{self._student_dni_column}, "
            f"{self._student_birth_date_column}, "
            f"{self._student_email_column}, "
            f"{self._student_address_column}, "
            f"{self._student_phone_column}"
            f") VALUES ($1, $2, $3, $4, $5, $6, $7, $8) "
            f"RETURNING {self._student_id_column} AS student_id"
        )

        async with pool.acquire() as conn:
            async with conn.transaction():
                user_row = await conn.fetchrow(
                    user_query,
                    payload["user_name"],
                    hash_password(payload["password"]),
                )
                student_row = await conn.fetchrow(
                    student_query,
                    user_row["user_id"],
                    payload["nombre"],
                    payload["apellido"],
                    payload["dni"],
                    payload["fecha_nacimiento"],
                    payload["email"],
                    payload.get("domicilio"),
                    payload.get("telefono"),
                )

        return {
            "user_id": str(user_row["user_id"]),
            "user_name": str(user_row["user_name"]),
            "student_id": str(student_row["student_id"]),
        }

    async def get_student_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        pool = await self._get_pool()
        query = (
            f"SELECT "
            f"u.{self._id_column} AS user_id, "
            f"u.{self._username_column} AS user_name, "
            f"s.{self._student_id_column} AS student_id, "
            f"s.{self._student_first_name_column} AS nombre, "
            f"s.{self._student_last_name_column} AS apellido, "
            f"s.{self._student_dni_column} AS dni, "
            f"s.{self._student_birth_date_column} AS fecha_nacimiento, "
            f"s.{self._student_email_column} AS email, "
            f"s.{self._student_address_column} AS domicilio, "
            f"s.{self._student_phone_column} AS telefono "
            f"FROM {self._users_table} u "
            f"JOIN {self._students_table} s ON s.{self._student_user_fk_column} = u.{self._id_column} "
            f"WHERE u.{self._id_column} = $1 "
            "LIMIT 1"
        )
        async with pool.acquire() as conn:
            row = await conn.fetchrow(query, user_id)

        if row is None:
            return None

        return {
            "user_id": str(row["user_id"]),
            "user_name": str(row["user_name"]),
            "student_id": str(row["student_id"]),
            "nombre": str(row["nombre"]),
            "apellido": str(row["apellido"]),
            "dni": str(row["dni"]),
            "fecha_nacimiento": row["fecha_nacimiento"],
            "email": str(row["email"]),
            "domicilio": None if row["domicilio"] is None else str(row["domicilio"]),
            "telefono": None if row["telefono"] is None else str(row["telefono"]),
        }

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


auth_repository = AuthRepository()
