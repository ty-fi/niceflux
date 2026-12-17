"""Sign in with your Miniflux account (decision 015).

A session is a random token in an HttpOnly cookie. niceflux stores only its SHA-256, so a copy of
the database can't be used to sign in.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from psycopg_pool import AsyncConnectionPool

COOKIE = "niceflux_session"
SESSION_DAYS = 90
MAX_FAILED_LOGINS = 5
FAILED_LOGIN_WINDOW = 60  # seconds


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_session(pool: AsyncConnectionPool) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM niceflux.sessions WHERE expires_at < %s", (now,))
        await conn.execute(
            "INSERT INTO niceflux.sessions (id, created_at, expires_at) VALUES (%s, %s, %s)",
            (_digest(token), now, now + timedelta(days=SESSION_DAYS)),
        )
    return token


async def session_valid(pool: AsyncConnectionPool, token: str | None) -> bool:
    if not token:
        return False
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT 1 FROM niceflux.sessions WHERE id = %s AND expires_at > now()", (_digest(token),))
        return await cur.fetchone() is not None


async def end_session(pool: AsyncConnectionPool, token: str | None) -> None:
    if token:
        async with pool.connection() as conn:
            await conn.execute("DELETE FROM niceflux.sessions WHERE id = %s", (_digest(token),))


async def end_all_sessions(pool: AsyncConnectionPool) -> None:
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM niceflux.sessions")


class LoginLimiter:
    """At most MAX_FAILED_LOGINS failed sign-ins per client address per minute."""

    def __init__(self):
        self._failures: dict[str, deque] = defaultdict(deque)

    def _recent(self, key: str) -> deque:
        failures = self._failures[key]
        cutoff = time.monotonic() - FAILED_LOGIN_WINDOW
        while failures and failures[0] < cutoff:
            failures.popleft()
        return failures

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= MAX_FAILED_LOGINS

    def failed(self, key: str) -> None:
        self._recent(key).append(time.monotonic())


async def require_session(request: Request) -> None:
    """Dependency for every /api route."""
    if not await session_valid(request.app.state.pool, request.cookies.get(COOKIE)):
        raise HTTPException(401, "sign in first")
