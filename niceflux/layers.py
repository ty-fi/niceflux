"""Moving feeds between layers (design.md §3.1)."""

from __future__ import annotations

from datetime import datetime, timezone

from psycopg_pool import AsyncConnectionPool

from .db import LAYERS
from .miniflux_api import MinifluxClient


class UnknownFeed(LookupError):
    pass


async def feed_layers(pool: AsyncConnectionPool) -> dict[int, str]:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT miniflux_feed_id, layer FROM niceflux.feeds WHERE gone_at IS NULL")
        return {r["miniflux_feed_id"]: r["layer"] for r in await cur.fetchall()}


async def set_layer(pool: AsyncConnectionPool, client: MinifluxClient, feed_id: int, layer: str,
                    source: str = "manual") -> str:
    """Move a feed to `layer`. Pausing or resuming also pauses or resumes it in Miniflux (004).
    Returns the previous layer."""
    if layer not in LAYERS:
        raise ValueError(f"unknown layer {layer!r}")
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT layer FROM niceflux.feeds WHERE miniflux_feed_id = %s AND gone_at IS NULL", (feed_id,))
        row = await cur.fetchone()
    if row is None:
        raise UnknownFeed(feed_id)
    current = row["layer"]
    if current == layer:
        return current

    if layer == "paused":
        await client.set_feed_disabled(feed_id, True)
    elif current == "paused":
        await client.set_feed_disabled(feed_id, False)

    async with pool.connection() as conn:
        await conn.execute(
            """UPDATE niceflux.feeds
               SET layer = %s,
                   layer_before_pause = CASE WHEN %s = 'paused' THEN %s ELSE NULL END,
                   layer_source = %s, layer_set_at = %s
               WHERE miniflux_feed_id = %s""",
            (layer, layer, current, source, datetime.now(timezone.utc), feed_id),
        )
    return current
