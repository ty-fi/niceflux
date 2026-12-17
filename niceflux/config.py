"""Settings from the environment (design.md §5.8)."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _str(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or default


def _int(name: str, default: int) -> int:
    value = _str(name)
    return int(value) if value else default


def _url(name: str) -> str | None:
    return (_str(name) or "").rstrip("/") or None


@dataclass(frozen=True)
class Settings:
    database_url: str
    miniflux_url: str
    miniflux_api_key: str
    nextflux_url: str | None = None
    linkflux_url: str | None = None
    faves_recent_posts: int = 3
    faves_days: int = 7
    stream_days: int = 2
    host: str = "0.0.0.0"
    port: int = 8000

    @classmethod
    def from_env(cls) -> "Settings":
        missing = [name for name in ("DATABASE_URL", "MINIFLUX_URL", "MINIFLUX_API_KEY") if not _str(name)]
        if missing:
            raise RuntimeError(f"required settings missing: {', '.join(missing)}")
        return cls(
            database_url=_str("DATABASE_URL"),
            miniflux_url=_url("MINIFLUX_URL"),
            miniflux_api_key=_str("MINIFLUX_API_KEY"),
            nextflux_url=_url("NEXTFLUX_URL"),
            linkflux_url=_url("LINKFLUX_URL"),
            faves_recent_posts=_int("FAVES_RECENT_POSTS", 3),
            faves_days=_int("FAVES_DAYS", 7),
            stream_days=_int("STREAM_DAYS", 2),
            host=_str("HOST", "0.0.0.0"),
            port=_int("PORT", 8000),
        )
