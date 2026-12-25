"""Password hashing and login tokens."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.infrastructure.models.user import User

ALGORITHM = "HS256"
# Compared against when the email is unknown, so both failures take equally long.
DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: Optional[str]) -> bool:
    ok = bcrypt.checkpw(password.encode(), (hashed or DUMMY_HASH).encode())
    return ok and hashed is not None


def new_reset_code() -> str:
    """Twenty random characters, without the ones people mix up (0/O, 1/I/L)."""

    raw = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(20))
    return "-".join(raw[i : i + 5] for i in range(0, 20, 5))


def hash_reset_code(code: str) -> str:
    # The code is random, not chosen by a person, so a plain fast hash is enough.
    return hashlib.sha256(re.sub(r"[^A-Z0-9]", "", code.upper()).encode()).hexdigest()


def check_reset_code(code: str, hashed: Optional[str]) -> bool:
    return hashed is not None and hmac.compare_digest(hash_reset_code(code), hashed)


def _stamp(user: User) -> str:
    """Changes with the password, so a new password signs out every other device."""

    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def create_token(user: User, settings: Settings) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_ttl_minutes)
    claims = {"sub": str(user.id), "pw": _stamp(user), "exp": expires}
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


async def user_from_token(token: str, db: AsyncSession, settings: Settings) -> Optional[User]:
    try:
        claims = jwt.decode(
            token, settings.jwt_secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub", "pw"]}
        )
        user = await db.get(User, uuid.UUID(claims["sub"]))
    except (jwt.PyJWTError, ValueError):
        return None
    return user if user and hmac.compare_digest(str(claims["pw"]), _stamp(user)) else None
