"""
Utilidades de seguridad para autenticacion y JWT.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import jwt
from jwt import InvalidTokenError
from passlib.context import CryptContext

from app.infrastructure.config import settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, password_hash: str) -> bool:
    return _pwd_context.verify(plain_password, password_hash)


def hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def create_access_token(subject: str, extra_claims: dict[str, Any] | None = None) -> tuple[str, int]:
    expires_delta = timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    expire_at = datetime.now(timezone.utc) + expires_delta

    payload: dict[str, Any] = {
        "sub": subject,
        "exp": expire_at,
        "jti": uuid4().hex,
    }
    if extra_claims:
        payload.update(extra_claims)

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str, verify_exp: bool = True) -> dict[str, Any]:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"verify_exp": verify_exp},
    )

    subject = payload.get("sub")
    user_name = payload.get("user_name")
    jti = payload.get("jti")
    if not subject or not user_name or not jti:
        raise InvalidTokenError("Token sin claims requeridas.")

    return payload


def get_token_revocation_data(token: str) -> tuple[str, str, datetime]:
    payload = decode_access_token(token, verify_exp=False)

    jti = payload.get("jti")
    subject = payload.get("sub")
    if not jti or not subject:
        raise InvalidTokenError("Token sin claims requeridas para revocacion.")

    exp = payload.get("exp")
    if isinstance(exp, datetime):
        expires_at = exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)
    elif isinstance(exp, (int, float)):
        expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)
    else:
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)

    return str(jti), str(subject), expires_at
