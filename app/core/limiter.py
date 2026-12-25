"""Shared SlowAPI limiter instance."""

import os

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

_settings = get_settings()

def caller(request: Request) -> str:
    """The visitor's address. On Vercel that is a header Vercel sets itself and visitors can't fake."""

    return (os.getenv("VERCEL") and request.headers.get("x-real-ip")) or get_remote_address(request)


limiter = Limiter(
    key_func=caller,
    default_limits=[_settings.rate_limit_default],
)
