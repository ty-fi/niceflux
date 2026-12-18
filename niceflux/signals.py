"""What you did with posts: events from the app, dismisses and ratings (decisions 002, 009, 010)."""

from __future__ import annotations

from datetime import datetime, timezone

from psycopg_pool import AsyncConnectionPool

from . import miniflux_db
from .miniflux_api import MinifluxClient
from .suggest import BULK_READ_MIN

CLIENT_EVENT_KINDS = ("open", "read_time", "open_original")
SOURCES = ("home", "stream", "digest", "blog", "history")


async def record_events(pool: AsyncConnectionPool, events: list[dict]) -> int:
    """Store events sent by the app, and keep post_state's opened_at and read_ms current."""
    events = [e for e in events if e.get("kind") in CLIENT_EVENT_KINDS]
    if not events:
        return 0
    now = datetime.now(timezone.utc)
    async with pool.connection() as conn, conn.transaction():
        for e in events:
            source = e.get("source") if e.get("source") in SOURCES else None
            await conn.execute(
                "INSERT INTO niceflux.events (entry_id, feed_id, kind, source, value, at) VALUES (%s, %s, %s, %s, %s, %s)",
                (e["entry_id"], e["feed_id"], e["kind"], source, e.get("value"), now))
            await conn.execute(
                """INSERT INTO niceflux.post_state (entry_id, feed_id, opened_at, read_ms)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (entry_id) DO UPDATE SET
                     opened_at = COALESCE(niceflux.post_state.opened_at, EXCLUDED.opened_at),
                     read_ms = COALESCE(niceflux.post_state.read_ms, 0) + COALESCE(EXCLUDED.read_ms, 0)""",
                (e["entry_id"], e["feed_id"], now if e["kind"] in ("open", "open_original") else None,
                 e.get("value") if e["kind"] == "read_time" else None))
    return len(events)


async def dismiss(pool: AsyncConnectionPool, client: MinifluxClient, posts: list[dict],
                  source: str | None) -> None:
    """Mark posts read in Miniflux without opening them, and log each as a skip (002).

    One API call for all of them: a whole blog dismissed at once is a bulk read in Miniflux too.
    """
    if not posts:
        return
    await client.mark_read([p["id"] for p in posts])
    now = datetime.now(timezone.utc)
    source = source if source in SOURCES else None
    async with pool.connection() as conn, conn.transaction():
        for p in posts:
            await conn.execute(
                "INSERT INTO niceflux.events (entry_id, feed_id, kind, source, at) VALUES (%s, %s, 'dismiss', %s, %s)",
                (p["id"], p["feed_id"], source, now))
            await conn.execute(
                """INSERT INTO niceflux.post_state (entry_id, feed_id, dismissed_at) VALUES (%s, %s, %s)
                   ON CONFLICT (entry_id) DO UPDATE SET dismissed_at = EXCLUDED.dismissed_at""",
                (p["id"], p["feed_id"], now))


async def rate(pool: AsyncConnectionPool, entry_id: int, feed_id: int, rating: int) -> None:
    """👍 is 1, ☹ is -1, 0 clears (009)."""
    now = datetime.now(timezone.utc)
    value = rating if rating in (1, -1) else None
    async with pool.connection() as conn, conn.transaction():
        await conn.execute(
            """INSERT INTO niceflux.post_state (entry_id, feed_id, rating, rated_at) VALUES (%s, %s, %s, %s)
               ON CONFLICT (entry_id) DO UPDATE SET rating = EXCLUDED.rating, rated_at = EXCLUDED.rated_at""",
            (entry_id, feed_id, value, now if value else None))
        await conn.execute(
            "INSERT INTO niceflux.events (entry_id, feed_id, kind, value, at) VALUES (%s, %s, 'rate', %s, %s)",
            (entry_id, feed_id, rating, now))


async def post_states(pool: AsyncConnectionPool, entry_ids: list[int]) -> dict[int, dict]:
    if not entry_ids:
        return {}
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT entry_id, rating, dismissed_at, opened_at FROM niceflux.post_state WHERE entry_id = ANY(%s::bigint[])",
            (list(entry_ids),))
        return {r["entry_id"]: r for r in await cur.fetchall()}


async def read_kinds(pool: AsyncConnectionPool, user_id: int) -> dict[int, str]:
    """entry id → 'read' (one at a time), 'bulk' (cleared in bulk) or 'dismissed', for read posts."""
    kinds = {r["id"]: "bulk" if r["bulk"] else "read"
             for r in await miniflux_db.read_history(pool, user_id, BULK_READ_MIN)}
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT entry_id FROM niceflux.post_state WHERE dismissed_at IS NOT NULL")
        for r in await cur.fetchall():
            if r["entry_id"] in kinds:
                kinds[r["entry_id"]] = "dismissed"
    return kinds
