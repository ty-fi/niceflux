"""Read-only SQL against Miniflux's own tables (design.md §5.1).

This is the only module that touches Miniflux's `public` schema. Every query is scoped to one
Miniflux user. If Miniflux renames or drops a column, queries raise SchemaChanged instead of a raw
database error, so the app can say what happened.
"""

from __future__ import annotations

from datetime import datetime

from psycopg import errors
from psycopg_pool import AsyncConnectionPool

# Miniflux's schema_version values the tests cover. 137 is Miniflux 2.3.6.
SUPPORTED_SCHEMA_VERSIONS = range(137, 138)

POST_COLUMNS = """
    e.id, e.feed_id, e.title, e.url, e.author, e.reading_time,
    e.published_at, e.created_at, e.changed_at, e.status::text AS status, e.starred
"""


class SchemaChanged(RuntimeError):
    """Miniflux's tables no longer look the way niceflux expects."""


async def _fetch(pool: AsyncConnectionPool, sql: str, params: tuple | dict = ()) -> list[dict]:
    try:
        async with pool.connection() as conn:
            cur = await conn.execute(sql, params)
            return await cur.fetchall()
    except (errors.UndefinedColumn, errors.UndefinedTable, errors.UndefinedObject) as exc:
        raise SchemaChanged(str(exc).splitlines()[0]) from exc


async def schema_version(pool: AsyncConnectionPool) -> int | None:
    rows = await _fetch(pool, "SELECT version FROM public.schema_version")
    try:
        return int(rows[0]["version"]) if rows else None
    except ValueError:
        return None


async def feeds(pool: AsyncConnectionPool, user_id: int) -> list[dict]:
    """Every feed of the user, with its category. `hidden` is Miniflux's hide_globally, on the feed
    or on its category (decision 017)."""
    return await _fetch(pool, """
        SELECT f.id, f.title, f.feed_url, f.site_url, f.category_id, c.title AS category_title,
               f.disabled, (f.hide_globally OR c.hide_globally) AS hidden
        FROM public.feeds f
        JOIN public.categories c ON c.id = f.category_id
        WHERE f.user_id = %s
        ORDER BY lower(f.title), f.id
    """, (user_id,))


async def recent_posts_per_feed(pool: AsyncConnectionPool, user_id: int, feed_ids: list[int],
                                per_feed: int) -> list[dict]:
    """The newest `per_feed` posts of each feed, newest first within a feed. A feed whose posts
    Miniflux has all cleaned up returns nothing (decision 013)."""
    if not feed_ids:
        return []
    return await _fetch(pool, f"""
        SELECT p.*
        FROM unnest(%s::bigint[]) AS f(id)
        CROSS JOIN LATERAL (
            SELECT {POST_COLUMNS}
            FROM public.entries e
            WHERE e.feed_id = f.id AND e.user_id = %s
            ORDER BY e.published_at DESC, e.id DESC
            LIMIT %s
        ) p
        ORDER BY p.feed_id, p.published_at DESC, p.id DESC
    """, (list(feed_ids), user_id, per_feed))


async def feed_posts(pool: AsyncConnectionPool, user_id: int, feed_id: int, limit: int = 200) -> list[dict]:
    """Every post Miniflux still has for one feed, newest first."""
    return await _fetch(pool, f"""
        SELECT {POST_COLUMNS}
        FROM public.entries e
        WHERE e.user_id = %s AND e.feed_id = %s
        ORDER BY e.published_at DESC, e.id DESC
        LIMIT %s
    """, (user_id, feed_id, limit))


async def posts_since(pool: AsyncConnectionPool, user_id: int, feed_ids: list[int], since: datetime,
                      until: datetime | None = None) -> list[dict]:
    """Posts from a set of feeds published in [since, until), newest first."""
    if not feed_ids:
        return []
    return await _fetch(pool, f"""
        SELECT {POST_COLUMNS}
        FROM public.entries e
        WHERE e.user_id = %s AND e.feed_id = ANY(%s::bigint[])
          AND e.published_at >= %s AND (%s::timestamptz IS NULL OR e.published_at < %s)
        ORDER BY e.published_at DESC, e.id DESC
    """, (user_id, list(feed_ids), since, until, until))


async def read_history(pool: AsyncConnectionPool, user_id: int, bulk_min: int) -> list[dict]:
    """Every post Miniflux has as read, with whether it was read in bulk: posts changed by one action
    share an exact `changed_at`, and groups of `bulk_min` or more are bulk reads (decision 007)."""
    return await _fetch(pool, """
        SELECT id, feed_id, changed_at,
               count(*) OVER (PARTITION BY changed_at) >= %s AS bulk
        FROM public.entries
        WHERE user_id = %s AND status = 'read'
    """, (bulk_min, user_id))


async def recent_reads(pool: AsyncConnectionPool, user_id: int, feed_ids: list[int], bulk_min: int,
                       since: datetime, skip_ids: list[int], limit: int, offset: int = 0) -> list[dict]:
    """Posts read one at a time since `since`, newest read first: not bulk reads (007), and not the
    posts in `skip_ids` (dismissed). Bulk is judged across all feeds, before narrowing to `feed_ids`."""
    if not feed_ids:
        return []
    return await _fetch(pool, """
        SELECT r.id, r.feed_id, r.title, r.changed_at
        FROM (
            SELECT id, feed_id, title, changed_at, count(*) OVER (PARTITION BY changed_at) AS n
            FROM public.entries
            WHERE user_id = %s AND status = 'read' AND changed_at >= %s
        ) r
        WHERE r.n < %s AND r.feed_id = ANY(%s::bigint[]) AND NOT (r.id = ANY(%s::bigint[]))
        ORDER BY r.changed_at DESC, r.id DESC
        LIMIT %s OFFSET %s
    """, (user_id, since, bulk_min, list(feed_ids), list(skip_ids), limit, offset))


async def post_counts(pool: AsyncConnectionPool, user_id: int, recent_since: datetime) -> list[dict]:
    """Per feed: how many posts Miniflux still has, and how many were published since `recent_since`."""
    return await _fetch(pool, """
        SELECT feed_id, count(*) AS total, count(*) FILTER (WHERE published_at >= %s) AS recent
        FROM public.entries
        WHERE user_id = %s
        GROUP BY feed_id
    """, (recent_since, user_id))


async def reads_since(pool: AsyncConnectionPool, user_id: int, since: datetime, bulk_min: int) -> list[dict]:
    """Posts that became read after `since`, with whether each was part of a bulk read (007)."""
    return await _fetch(pool, """
        SELECT id, feed_id, changed_at,
               count(*) OVER (PARTITION BY changed_at) >= %s AS bulk
        FROM public.entries
        WHERE user_id = %s AND status = 'read' AND changed_at > %s
    """, (bulk_min, user_id, since))


async def digest_weeks(pool: AsyncConnectionPool, user_id: int, feed_ids: list[int], tz: str,
                       since: datetime) -> list[dict]:
    """Post counts per (week, category), and when Miniflux fetched the newest of them. Weeks start
    on Sunday in `tz` (decision 018)."""
    if not feed_ids:
        return []
    return await _fetch(pool, """
        SELECT (date_trunc('week', (e.published_at AT TIME ZONE %s) + interval '1 day')
                - interval '1 day')::date AS week,
               f.category_id, c.title AS category_title, count(*) AS posts, max(e.created_at) AS newest
        FROM public.entries e
        JOIN public.feeds f ON f.id = e.feed_id
        JOIN public.categories c ON c.id = f.category_id
        WHERE e.user_id = %s AND e.feed_id = ANY(%s::bigint[]) AND e.published_at >= %s
        GROUP BY 1, 2, 3
    """, (tz, user_id, list(feed_ids), since))


async def post_cards(pool: AsyncConnectionPool, user_id: int, entry_ids: list[int]) -> dict[int, dict]:
    """For Nextflux-style cards: a short text preview and the first https image of each post."""
    if not entry_ids:
        return {}
    rows = await _fetch(pool, """
        SELECT id,
               left(regexp_replace(regexp_replace(left(coalesce(content, ''), 8000), '<[^>]*>', ' ', 'g'),
                                   '\\s+', ' ', 'g'), 300) AS preview,
               substring(coalesce(content, '') from '<img[^>]+src="(https://[^"]+)"') AS image
        FROM public.entries
        WHERE user_id = %s AND id = ANY(%s::bigint[])
    """, (user_id, list(entry_ids)))
    return {r["id"]: r for r in rows}


async def entry_feed(pool: AsyncConnectionPool, user_id: int, entry_id: int) -> dict | None:
    """Which feed a post belongs to, and the feed's title."""
    rows = await _fetch(pool, """
        SELECT e.id, e.feed_id, f.title AS feed_title, e.status::text AS status
        FROM public.entries e JOIN public.feeds f ON f.id = e.feed_id
        WHERE e.user_id = %s AND e.id = %s
    """, (user_id, entry_id))
    return rows[0] if rows else None
