"""The read poller: record reads made anywhere in Miniflux, one at a time or in bulk (decision 007)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool

from . import db, miniflux_db
from .setup import READ_LOG_CHECKPOINT_KEY
from .suggest import BULK_READ_MIN

READ_POLL_MINUTES = 3
# Look back a little past the checkpoint: a transaction can commit after a later one started, and
# its posts then carry an earlier changed_at. Already-logged posts are skipped.
OVERLAP = timedelta(minutes=5)


async def poll_reads(pool: AsyncConnectionPool, user_id: int) -> dict:
    """Log posts that became read since the last poll. The first poll on a new install only sets
    the checkpoint: first-run setup backfills the history (020)."""
    checkpoint = await db.get_state(pool, READ_LOG_CHECKPOINT_KEY)
    if checkpoint is None:
        await db.set_state(pool, READ_LOG_CHECKPOINT_KEY, datetime.now(timezone.utc).isoformat())
        return {"logged": 0, "bulk": 0}

    since = datetime.fromisoformat(checkpoint) - OVERLAP
    reads = await miniflux_db.reads_since(pool, user_id, since, BULK_READ_MIN)
    if not reads:
        return {"logged": 0, "bulk": 0}

    async with pool.connection() as conn, conn.transaction():
        cur = await conn.execute(
            "INSERT INTO niceflux.miniflux_read_log (entry_id, feed_id, changed_at, bulk) "
            "SELECT * FROM unnest(%s::bigint[], %s::bigint[], %s::timestamptz[], %s::boolean[]) "
            "ON CONFLICT (entry_id) DO NOTHING RETURNING bulk",
            ([r["id"] for r in reads], [r["feed_id"] for r in reads],
             [r["changed_at"] for r in reads], [r["bulk"] for r in reads]),
        )
        logged = await cur.fetchall()
    newest = max(r["changed_at"] for r in reads)
    if newest > datetime.fromisoformat(checkpoint):
        await db.set_state(pool, READ_LOG_CHECKPOINT_KEY, newest.isoformat())
    return {"logged": len(logged), "bulk": sum(1 for r in logged if r["bulk"])}
