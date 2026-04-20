"""
Repositorio persistente para revocacion de JWT en Neon PostgreSQL.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import asyncpg

from app.infrastructure.config import settings

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class TokenRevocationRepository:
    def __init__(self) -> None:
        self._pool: asyncpg.Pool | None = None
        self._table = self._safe_identifier(settings.JWT_REVOKED_TABLE)
        self._jti_column = self._safe_identifier(settings.JWT_REVOKED_JTI_COLUMN)
        self._user_id_column = self._safe_identifier(settings.JWT_REVOKED_USER_ID_COLUMN)
        self._expires_at_column = self._safe_identifier(settings.JWT_REVOKED_EXPIRES_AT_COLUMN)
        self._created_at_column = self._safe_identifier(settings.JWT_REVOKED_CREATED_AT_COLUMN)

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

    async def initialize(self) -> None:
        pool = await self._get_pool()
        create_table_query = (
            f"CREATE TABLE IF NOT EXISTS {self._table} ("
            f"{self._jti_column} VARCHAR(64) PRIMARY KEY, "
            f"{self._user_id_column} VARCHAR(255) NOT NULL, "
            f"{self._expires_at_column} TIMESTAMPTZ NOT NULL, "
            f"{self._created_at_column} TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            ")"
        )
        create_index_query = (
            f"CREATE INDEX IF NOT EXISTS idx_{self._table}_{self._expires_at_column} "
            f"ON {self._table} ({self._expires_at_column})"
        )

        async with pool.acquire() as conn:
            await conn.execute(create_table_query)
            await conn.execute(create_index_query)

    async def revoke_token(self, jti: str, user_id: str, expires_at: datetime) -> None:
        pool = await self._get_pool()
        query = (
            f"INSERT INTO {self._table} "
            f"({self._jti_column}, {self._user_id_column}, {self._expires_at_column}) "
            "VALUES ($1, $2, $3) "
            f"ON CONFLICT ({self._jti_column}) DO NOTHING"
        )

        async with pool.acquire() as conn:
            await conn.execute(query, jti, user_id, expires_at)

    async def is_token_revoked(self, jti: str) -> bool:
        pool = await self._get_pool()
        query = (
            f"SELECT EXISTS("
            f"SELECT 1 FROM {self._table} "
            f"WHERE {self._jti_column} = $1 "
            f"AND {self._expires_at_column} > NOW()"
            ") AS revoked"
        )

        async with pool.acquire() as conn:
            row = await conn.fetchrow(query, jti)

        return bool(row and row["revoked"])

    async def cleanup_expired(self) -> None:
        pool = await self._get_pool()
        query = f"DELETE FROM {self._table} WHERE {self._expires_at_column} <= NOW()"

        async with pool.acquire() as conn:
            await conn.execute(query)

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


token_revocation_repository = TokenRevocationRepository()
