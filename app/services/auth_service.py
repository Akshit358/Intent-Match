"""Password hashing and login tokens."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
import jwt
from sqlalchemy import select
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


class GoogleRefused(ValueError):
    pass


GOOGLE_KEYS = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", cache_keys=True, timeout=10)


def _google_key(credential: str) -> Any:
    return GOOGLE_KEYS.get_signing_key_from_jwt(credential).key


async def read_google(credential: str, client_id: str) -> dict[str, Any]:
    """Google's facts about the person, once its signature and the app it was meant for check out."""

    try:
        key = await asyncio.to_thread(_google_key, credential)
        claims = jwt.decode(
            credential,
            key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            options={"require": ["exp", "iat", "aud", "iss", "sub", "email"]},
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise GoogleRefused("Google sign-in didn't work. Please try again.") from exc
    if claims.get("email_verified") is not True:
        raise GoogleRefused("Google hasn't confirmed that email address yet.")
    return claims


async def google_user(db: AsyncSession, claims: dict[str, Any]) -> tuple[User, bool]:
    """Finds or makes the account. The flag says whether it took over a password account."""

    user = await db.scalar(select(User).where(User.google_sub == claims["sub"]))
    if user:
        return user, False
    email = claims["email"].lower()
    user = await db.scalar(select(User).where(User.email == email).with_for_update())
    if user is None:
        user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(40)), google_sub=claims["sub"])
        db.add(user)
        await db.commit()
        return user, False
    # Google only vouches for who owns an address today if it runs that address.
    if user.google_sub or not (email.endswith("@gmail.com") or claims.get("hd")):
        raise GoogleRefused("That email already has an account here. Sign in with its password.")
    # We never checked the email of a password account, so whoever made it may not own it.
    # Google has now: end the old password, reset code and sessions.
    user.google_sub, user.reset_code_hash = claims["sub"], None
    user.password_hash = hash_password(secrets.token_urlsafe(40))
    await db.commit()
    return user, True
