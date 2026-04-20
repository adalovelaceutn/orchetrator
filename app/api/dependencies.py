"""
Dependencias FastAPI para autenticacion JWT.
"""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from app.api.schemas import AuthenticatedUser
from app.infrastructure.security import decode_access_token
from app.infrastructure.token_revocation_repository import token_revocation_repository

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_bearer_credentials(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> HTTPAuthorizationCredentials:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Se requiere un token Bearer.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials


async def get_token_payload(
    credentials: HTTPAuthorizationCredentials = Depends(get_bearer_credentials),
) -> dict:
    try:
        payload = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido, expirado o revocado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if await token_revocation_repository.is_token_revoked(str(payload["jti"])):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido, expirado o revocado.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload


async def get_current_user(
    payload: dict = Depends(get_token_payload),
) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=str(payload["sub"]),
        user_name=str(payload["user_name"]),
    )
