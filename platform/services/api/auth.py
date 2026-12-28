"""Authentication and role-based access (Module 1).

Roles follow audit 16.5. No role can open a gate or delete an audit event, the
administrator included; those paths do not exist in the service layer.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

JWT_SECRET_ENV = "HI_JWT_SECRET"
_LEGACY_JWT_SECRET_ENV = "HATCHERY_JWT_SECRET"
_DEV_SECRET = "development-only-key-not-for-deployment-0123456789abcdef"


def is_production() -> bool:
    """One place decides what production means, so guards cannot drift apart."""
    return os.environ.get("HI_ENV", "development").lower() in {"production", "prod"}


def resolve_jwt_secret() -> str:
    """The signing secret, with one canonical name and no production default.

    HI_JWT_SECRET is canonical; HATCHERY_JWT_SECRET is still read so an existing
    deployment keeps working. In production the development default is refused
    outright: a service that signs tokens with a published constant is not
    authenticating anyone, and it would start up looking entirely healthy.
    """
    secret = os.environ.get(JWT_SECRET_ENV) or os.environ.get(_LEGACY_JWT_SECRET_ENV)
    if is_production():
        if not secret:
            raise RuntimeError(
                f"{JWT_SECRET_ENV} is not set and HI_ENV is production. Refusing to "
                "sign tokens with a development key.")
        if secret == _DEV_SECRET:
            raise RuntimeError(
                "The development JWT key is set in production. Refusing to start.")
        if len(secret.encode()) < 32:
            raise RuntimeError(
                f"{JWT_SECRET_ENV} must be at least 32 bytes for HS256.")
    return secret or _DEV_SECRET


_SECRET = resolve_jwt_secret()
_ALGO = "HS256"
_bearer = HTTPBearer(auto_error=False)


class Role(str, Enum):
    HATCHERY_OPERATOR = "hatchery_operator"
    LABORATORY = "laboratory"
    RESEARCHER = "researcher"
    DATA_STEWARD = "data_steward"
    ADMINISTRATOR = "administrator"


@dataclass(frozen=True)
class Principal:
    username: str
    role: Role
    hatchery_id: str | None = None


def issue_token(username: str, role: Role, hatchery_id: str | None = None,
                ttl_minutes: int = 60) -> str:
    payload = {
        "sub": username, "role": role.value, "hatchery_id": hatchery_id,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes),
    }
    return jwt.encode(payload, _SECRET, algorithm=_ALGO)


def current_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Principal:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        claims = jwt.decode(creds.credentials, _SECRET, algorithms=[_ALGO])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"invalid token: {exc}") from exc
    return Principal(claims["sub"], Role(claims["role"]), claims.get("hatchery_id"))


def require_roles(*roles: Role):
    def _dep(p: Principal = Depends(current_principal)) -> Principal:
        if p.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"role {p.role.value} may not perform this action")
        return p
    return _dep


def assert_tenant(p: Principal, hatchery_id: str) -> None:
    """Belt and braces alongside PostgreSQL row-level security (audit 16.5)."""
    if p.role in (Role.RESEARCHER, Role.DATA_STEWARD, Role.ADMINISTRATOR):
        return
    if p.hatchery_id != hatchery_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "this role may only access its own hatchery")
