"""Passwords, JWTs, API keys and role guards.

A token may arrive as `Authorization: Bearer <jwt|api key>`, as `X-API-Key`, or as `?token=`
(the console needs the query form for <img>, <video>, <a> and the WebSocket).
"""
from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlmodel import Session, select

from .models import ApiKey, User

ROLES = ("viewer", "operator", "admin")
API_KEY_PREFIX = "ck_"
TOKEN_TTL_S = 7 * 86400
_BCRYPT_ROUNDS = {"value": 12}


def set_fast_hashing(fast: bool) -> None:
    _BCRYPT_ROUNDS["value"] = 4 if fast else 12


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(_BCRYPT_ROUNDS["value"])).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def make_token(secret: str, user: User) -> str:
    now = int(time.time())
    return jwt.encode({"sub": str(user.id), "role": user.role, "iat": now, "exp": now + TOKEN_TTL_S},
                      secret, algorithm="HS256")


def new_api_key() -> tuple[str, str]:
    key = API_KEY_PREFIX + secrets.token_hex(20)
    return key, hash_key(key)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(slots=True)
class Principal:
    id: int
    username: str
    role: str
    language: str
    via: str = "jwt"                 # jwt | api_key

    def at_least(self, role: str) -> bool:
        return ROLES.index(self.role) >= ROLES.index(role)


def user_dict(u: User) -> dict:
    return {"id": u.id, "username": u.username, "role": u.role, "language": u.language}


def extract_token(request) -> str | None:  # Request or WebSocket
    h = request.headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip() or None
    k = request.headers.get("x-api-key")
    if k:
        return k.strip()
    return request.query_params.get("token") or None


def resolve(ctx, token: str | None) -> Principal | None:
    if not token:
        return None
    if token.startswith(API_KEY_PREFIX):
        with Session(ctx.db) as s:
            row = s.exec(select(ApiKey).where(ApiKey.key_hash == hash_key(token))).first()
            if row is None:
                return None
            now = time.time()
            if not row.last_used_ts or now - row.last_used_ts > 30:
                row.last_used_ts = now
                s.add(row)
                s.commit()
            role = "operator" if row.scope == "ingest" else "viewer"
            return Principal(id=-(row.id or 0), username=f"key:{row.name}", role=role, language="kk", via="api_key")
    try:
        claims = jwt.decode(token, ctx.secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    try:
        uid = int(claims.get("sub", "0"))
    except ValueError:
        return None
    with Session(ctx.db) as s:
        u = s.get(User, uid)
        if u is None:
            return None
        return Principal(id=u.id, username=u.username, role=u.role, language=u.language)


def current(request: Request) -> Principal:
    p = resolve(request.app.state.ctx, extract_token(request))
    if p is None:
        raise HTTPException(401, "not authenticated")
    return p


def require(role: str):
    def dep(p: Principal = Depends(current)) -> Principal:
        if not p.at_least(role):
            raise HTTPException(403, f"{role} role required")
        return p
    return dep


viewer = require("viewer")
operator = require("operator")
admin = require("admin")


def module_guard(request: Request) -> Principal:
    """Guard for module routers: any user may read; viewers may not change anything."""
    p = current(request)
    if request.method not in ("GET", "HEAD", "OPTIONS") and not p.at_least("operator"):
        raise HTTPException(403, "operator role required")
    return p
