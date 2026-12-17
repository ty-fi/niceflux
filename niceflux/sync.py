"""Feed sync: keep niceflux.feeds in step with Miniflux's feeds (design.md §5.3)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool

from . import miniflux_db

FEED_SYNC_MINUTES = 10
GONE_FEED_DAYS = 90  # rows for feeds that left Miniflux are kept this long, in case of a resubscribe


async def sync_feeds(pool: AsyncConnectionPool, user_id: int, now: datetime | None = None) -> dict:
    """Add new feeds as Following, re-match resubscribed feeds by URL, mirror Miniflux's `disabled`
    into Paused and back, and mark feeds that disappeared."""
    now = now or datetime.now(timezone.utc)
    miniflux_feeds = await miniflux_db.feeds(pool, user_id)
    counts = {"added": 0, "rematched": 0, "paused": 0, "resumed": 0, "gone": 0, "deleted": 0}

    async with pool.connection() as conn, conn.transaction():
        cur = await conn.execute("SELECT * FROM niceflux.feeds")
        rows = {r["miniflux_feed_id"]: r for r in await cur.fetchall()}
        gone_by_url = {r["feed_url"]: r for r in rows.values() if r["gone_at"] is not None}
        present = set()

        for feed in miniflux_feeds:
            feed_id = feed["id"]
            present.add(feed_id)
            row = rows.get(feed_id)

            if row is None:
                old = gone_by_url.pop(feed["feed_url"], None)
                if old is not None and old["miniflux_feed_id"] not in present:
                    # Unsubscribed and subscribed again: Miniflux gave it a new id. Keep its layer.
                    await conn.execute(
                        "UPDATE niceflux.feeds SET miniflux_feed_id = %s, gone_at = NULL "
                        "WHERE miniflux_feed_id = %s",
                        (feed_id, old["miniflux_feed_id"]),
                    )
                    row = {**old, "miniflux_feed_id": feed_id, "gone_at": None}
                    counts["rematched"] += 1
                else:
                    await conn.execute(
                        "INSERT INTO niceflux.feeds (miniflux_feed_id, feed_url, first_seen) VALUES (%s, %s, %s)",
                        (feed_id, feed["feed_url"], now),
                    )
                    row = {"layer": "following", "layer_before_pause": None, "gone_at": None,
                           "feed_url": feed["feed_url"]}
                    counts["added"] += 1
            elif row["gone_at"] is not None or row["feed_url"] != feed["feed_url"]:
                await conn.execute(
                    "UPDATE niceflux.feeds SET gone_at = NULL, feed_url = %s WHERE miniflux_feed_id = %s",
                    (feed["feed_url"], feed_id),
                )

            # Paused mirrors Miniflux's `disabled`, remembering the layer to return to.
            if feed["disabled"] and row["layer"] != "paused":
                await conn.execute(
                    "UPDATE niceflux.feeds SET layer_before_pause = layer, layer = 'paused', "
                    "layer_source = 'miniflux', layer_set_at = %s WHERE miniflux_feed_id = %s",
                    (now, feed_id),
                )
                counts["paused"] += 1
            elif not feed["disabled"] and row["layer"] == "paused":
                await conn.execute(
                    "UPDATE niceflux.feeds SET layer = COALESCE(layer_before_pause, 'following'), "
                    "layer_before_pause = NULL, layer_source = 'miniflux', layer_set_at = %s "
                    "WHERE miniflux_feed_id = %s",
                    (now, feed_id),
                )
                counts["resumed"] += 1

        cur = await conn.execute(
            "UPDATE niceflux.feeds SET gone_at = %s "
            "WHERE gone_at IS NULL AND NOT (miniflux_feed_id = ANY(%s::bigint[]))",
            (now, list(present)),
        )
        counts["gone"] = cur.rowcount
        cur = await conn.execute(
            "DELETE FROM niceflux.feeds WHERE gone_at < %s",
            (now - timedelta(days=GONE_FEED_DAYS),),
        )
        counts["deleted"] = cur.rowcount

    return counts
