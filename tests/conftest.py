"""Shared fixtures. Integration tests need a scratch Postgres in TEST_DATABASE_URL (CI provides one).

Each test gets a fresh copy of the Miniflux tables niceflux reads (tests/miniflux_schema.sql) and an
empty `niceflux` schema. Tests that write to the database are skipped when TEST_DATABASE_URL is unset.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest

from niceflux import db

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
SCHEMA_SQL = (Path(__file__).parent / "miniflux_schema.sql").read_text()
needs_db = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")


def ago(**kwargs) -> datetime:
    return datetime.now(timezone.utc) - timedelta(**kwargs)


class Miniflux:
    """Writes rows into the stand-in Miniflux tables, the way Miniflux itself would."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self._n = 0

    def user(self, username: str = "me") -> int:
        return self.conn.execute(
            "INSERT INTO public.users (username) VALUES (%s) RETURNING id", (username,)).fetchone()[0]

    def category(self, user_id: int, title: str = "Blogs", hidden: bool = False) -> int:
        return self.conn.execute(
            "INSERT INTO public.categories (user_id, title, hide_globally) VALUES (%s, %s, %s) RETURNING id",
            (user_id, title, hidden)).fetchone()[0]

    def feed(self, user_id: int, category_id: int, title: str, *, url: str | None = None,
             disabled: bool = False, hidden: bool = False) -> int:
        url = url or f"https://{title.lower().replace(' ', '-')}.example/feed.xml"
        return self.conn.execute(
            "INSERT INTO public.feeds (user_id, category_id, title, feed_url, site_url, disabled, hide_globally) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (user_id, category_id, title, url, url.rsplit("/", 1)[0], disabled, hidden)).fetchone()[0]

    def entry(self, user_id: int, feed_id: int, *, title: str | None = None, published: datetime | None = None,
              status: str = "unread", reading_time: int = 3) -> int:
        self._n += 1
        published = published or ago(hours=self._n)
        return self.conn.execute(
            "INSERT INTO public.entries (user_id, feed_id, hash, published_at, created_at, title, url, status, reading_time) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (user_id, feed_id, f"h{self._n}", published, published, title or f"Post {self._n}",
             f"https://example.com/p/{self._n}", status, reading_time)).fetchone()[0]

    def set_feed(self, feed_id: int, **columns) -> None:
        sets = ", ".join(f"{name} = %s" for name in columns)
        self.conn.execute(f"UPDATE public.feeds SET {sets} WHERE id = %s", (*columns.values(), feed_id))

    def delete_feed(self, feed_id: int) -> None:
        self.conn.execute("DELETE FROM public.feeds WHERE id = %s", (feed_id,))


@pytest.fixture
def miniflux():
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute(SCHEMA_SQL)
        yield Miniflux(conn)


@pytest.fixture
async def pool(miniflux):
    pool = await db.open_pool(DATABASE_URL)
    await db.migrate(pool)
    yield pool
    await pool.close()
