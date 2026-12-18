"""niceflux's own storage, in the `niceflux` schema (design.md §5.2).

Miniflux's tables are only ever read, and only from miniflux_db.py.
"""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

LAYERS = ("faves", "following", "background", "paused", "stream")

SCHEMA_SQL = """
-- One row per Miniflux feed, holding only what niceflux owns. Titles and categories are read live.
CREATE TABLE IF NOT EXISTS niceflux.feeds (
    miniflux_feed_id    bigint PRIMARY KEY,
    feed_url            text NOT NULL,
    layer               text NOT NULL DEFAULT 'following'
                        CHECK (layer IN ('faves','following','background','paused','stream')),
    layer_before_pause  text,
    layer_set_at        timestamptz,
    layer_source        text,
    never_suggest       boolean NOT NULL DEFAULT false,
    first_seen          timestamptz NOT NULL DEFAULT now(),
    gone_at             timestamptz
);
CREATE INDEX IF NOT EXISTS feeds_feed_url_idx ON niceflux.feeds (feed_url);

CREATE TABLE IF NOT EXISTS niceflux.post_state (
    entry_id      bigint PRIMARY KEY,
    feed_id       bigint NOT NULL,
    opened_at     timestamptz,
    dismissed_at  timestamptz,
    rating        smallint CHECK (rating IN (-1, 1)),
    rated_at      timestamptz,
    read_ms       integer
);

CREATE TABLE IF NOT EXISTS niceflux.events (
    id        bigserial PRIMARY KEY,
    entry_id  bigint NOT NULL,
    feed_id   bigint NOT NULL,
    kind      text NOT NULL,
    source    text,
    value     integer,
    at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS events_feed_at_idx ON niceflux.events (feed_id, at);

CREATE TABLE IF NOT EXISTS niceflux.miniflux_read_log (
    entry_id    bigint PRIMARY KEY,
    feed_id     bigint NOT NULL,
    changed_at  timestamptz NOT NULL,
    bulk        boolean NOT NULL
);
CREATE INDEX IF NOT EXISTS miniflux_read_log_feed_idx ON niceflux.miniflux_read_log (feed_id, changed_at);

CREATE TABLE IF NOT EXISTS niceflux.suggestions (
    id            bigserial PRIMARY KEY,
    feed_id       bigint NOT NULL,
    from_layer    text NOT NULL,
    to_layer      text NOT NULL,
    trigger       text NOT NULL,
    evidence      jsonb NOT NULL,
    status        text NOT NULL DEFAULT 'pending',
    snooze_until  timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    resolved_at   timestamptz
);

CREATE TABLE IF NOT EXISTS niceflux.sessions (
    id          text PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);

-- When each digest (a category's week) was last opened, so the list can show it as read (032).
CREATE TABLE IF NOT EXISTS niceflux.digest_opens (
    category_id  bigint NOT NULL,
    week         date NOT NULL,
    opened_at    timestamptz NOT NULL,
    PRIMARY KEY (category_id, week)
);

CREATE TABLE IF NOT EXISTS niceflux.state (
    key    text PRIMARY KEY,
    value  text NOT NULL
);
"""


async def open_pool(database_url: str) -> AsyncConnectionPool:
    pool = AsyncConnectionPool(
        database_url, min_size=1, max_size=5, open=False,
        kwargs={"autocommit": True, "row_factory": dict_row},
    )
    await pool.open(wait=True, timeout=30)
    return pool


async def migrate(pool: AsyncConnectionPool) -> None:
    async with pool.connection() as conn:
        # Even CREATE SCHEMA IF NOT EXISTS needs CREATE on the database, which the least-privilege
        # role from deploy/init-niceflux.sql doesn't have. That script creates the schema instead.
        cur = await conn.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'niceflux'")
        if await cur.fetchone() is None:
            await conn.execute("CREATE SCHEMA niceflux")
        await conn.execute(SCHEMA_SQL)


async def get_state(pool: AsyncConnectionPool, key: str, default: str | None = None) -> str | None:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT value FROM niceflux.state WHERE key = %s", (key,))
        row = await cur.fetchone()
    return row["value"] if row else default


async def set_state(pool: AsyncConnectionPool, key: str, value: str) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO niceflux.state (key, value) VALUES (%s, %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
            (key, value),
        )
