"""First run: propose a layer for every feed from Miniflux's history (decision 020)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool

from . import db, miniflux_db
from .layers import feed_layers, set_layer
from .miniflux_api import MinifluxClient
from .suggest import BULK_READ_MIN, STREAM_RATE_DAYS, FeedHistory, proposed_layer

SETUP_DONE_KEY = "setup_done_at"
READ_LOG_CHECKPOINT_KEY = "read_log_checkpoint"
LAYER_ORDER = ("faves", "following", "stream", "background", "paused")


async def needs_setup(pool: AsyncConnectionPool) -> bool:
    return await db.get_state(pool, SETUP_DONE_KEY) is None


async def proposals(pool: AsyncConnectionPool, user_id: int) -> dict:
    """Every visible feed with its current and proposed layer and the reason, plus the hidden count."""
    now = datetime.now(timezone.utc)
    feeds = await miniflux_db.feeds(pool, user_id)
    visible = [f for f in feeds if not f["hidden"]]
    reads = await miniflux_db.read_history(pool, user_id, BULK_READ_MIN)
    counts = {r["feed_id"]: r for r in await miniflux_db.post_counts(
        pool, user_id, now - timedelta(days=STREAM_RATE_DAYS))}
    recent = await miniflux_db.recent_posts_per_feed(pool, user_id, [f["id"] for f in visible], per_feed=5)
    current = await feed_layers(pool)

    bulk_by_entry = {r["id"]: r["bulk"] for r in reads}
    single = Counter(r["feed_id"] for r in reads if not r["bulk"])
    bulk = Counter(r["feed_id"] for r in reads if r["bulk"])
    last_five: dict[int, list[str]] = {}
    for post in recent:
        if post["status"] != "read":
            status = "unread"
        else:
            status = "bulk" if bulk_by_entry.get(post["id"]) else "read"
        last_five.setdefault(post["feed_id"], []).append(status)

    rows = []
    for feed in visible:
        c = counts.get(feed["id"], {})
        layer, reason = proposed_layer(FeedHistory(
            disabled=bool(feed["disabled"]),
            total_posts=c.get("total", 0),
            recent_posts=c.get("recent", 0),
            last_five=last_five.get(feed["id"], []),
            single_reads=single[feed["id"]],
            bulk_reads=bulk[feed["id"]],
        ))
        rows.append({
            "feed_id": feed["id"], "title": feed["title"], "category": feed["category_title"],
            "current": current.get(feed["id"]), "proposed": layer, "reason": reason,
            "squares": last_five.get(feed["id"], []),
        })
    rows.sort(key=lambda r: (LAYER_ORDER.index(r["proposed"]), r["title"].lower()))
    return {"feeds": rows, "hidden": len(feeds) - len(visible)}


async def backfill_read_log(pool: AsyncConnectionPool, user_id: int) -> int:
    """Record Miniflux's past reads in niceflux's read log, so suggestions have history from day one."""
    reads = await miniflux_db.read_history(pool, user_id, BULK_READ_MIN)
    if not reads:
        return 0
    async with pool.connection() as conn, conn.transaction():
        async with conn.cursor() as cur:
            await cur.executemany(
                "INSERT INTO niceflux.miniflux_read_log (entry_id, feed_id, changed_at, bulk) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (entry_id) DO NOTHING",
                [(r["id"], r["feed_id"], r["changed_at"], r["bulk"]) for r in reads],
            )
    checkpoint = max(r["changed_at"] for r in reads)
    current = await db.get_state(pool, READ_LOG_CHECKPOINT_KEY)
    if current is None or datetime.fromisoformat(current) < checkpoint:
        await db.set_state(pool, READ_LOG_CHECKPOINT_KEY, checkpoint.isoformat())
    return len(reads)


async def apply(pool: AsyncConnectionPool, client: MinifluxClient, user_id: int,
                assignments: dict[int, str]) -> dict:
    """Apply the reviewed layers, backfill the read log and mark setup as done.

    Setup layers get layer_source 'setup', which doesn't start the suggestion cooldown (020).
    """
    current = await feed_layers(pool)
    moved = 0
    for feed_id, layer in assignments.items():
        if feed_id in current and current[feed_id] != layer:
            await set_layer(pool, client, feed_id, layer, source="setup")
            moved += 1
    logged = await backfill_read_log(pool, user_id)
    await db.set_state(pool, SETUP_DONE_KEY, datetime.now(timezone.utc).isoformat())
    return {"moved": moved, "reads_logged": logged}
