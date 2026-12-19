"""Data for the Stream, the digests, blog pages and Curate (design.md §4.5–4.8)."""

from __future__ import annotations

import html
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from psycopg_pool import AsyncConnectionPool

from . import miniflux_db
from .config import Settings
from .layers import feed_layers
from .signals import post_states, read_kinds
from .suggest import BULK_READ_MIN

HISTORY_DAYS = 180        # what Miniflux keeps (decision 013)
CURATE_RECENT_POSTS = 10  # "read N of the last 10"
VOLUME_DAYS = 30
DIGEST_LAYERS = ("faves", "following", "background")  # not Stream, not Paused (004)


def post_json(p: dict, feed_titles: dict[int, str] | None = None) -> dict:
    post = {
        "id": p["id"], "feed_id": p["feed_id"], "title": p["title"], "url": p["url"],
        "reading_time": p["reading_time"], "published_at": p["published_at"].isoformat(),
        "read": p["status"] == "read",
    }
    if feed_titles is not None:
        post["feed_title"] = feed_titles.get(p["feed_id"], "")
    return post


async def _visible_feeds(pool: AsyncConnectionPool, user_id: int) -> tuple[list[dict], dict[int, str]]:
    layers = await feed_layers(pool)
    feeds = [f for f in await miniflux_db.feeds(pool, user_id) if not f["hidden"]]
    for f in feeds:
        f["layer"] = layers.get(f["id"], "following")
    return feeds, layers


# ---------------------------------------------------------------- Stream (004, 017, 041)

async def stream(pool: AsyncConnectionPool, settings: Settings, user_id: int, now: datetime | None = None) -> dict:
    """The last `STREAM_DAYS` of Stream posts, by category, then by feed (041). Categories and feeds
    are sorted by their newest post; feeds without posts in the window are left out."""
    now = now or datetime.now(timezone.utc)
    feeds, _ = await _visible_feeds(pool, user_id)
    stream_feeds = {f["id"]: f for f in feeds if f["layer"] == "stream"}
    posts = await miniflux_db.posts_since(pool, user_id, list(stream_feeds), now - timedelta(days=settings.stream_days))
    cards = await miniflux_db.post_cards(pool, user_id, [p["id"] for p in posts])
    categories: dict[int, dict] = {}
    for p in posts:  # newest first, so categories and feeds come out by their newest post
        f = stream_feeds[p["feed_id"]]
        cat = categories.setdefault(f["category_id"], {
            "category_id": f["category_id"], "title": f["category_title"],
            "latest_at": p["published_at"].isoformat(), "feeds": {}})
        feed = cat["feeds"].setdefault(f["id"], {
            "feed_id": f["id"], "title": f["title"], "latest_at": p["published_at"].isoformat(), "posts": []})
        post = post_json(p, {f["id"]: f["title"]})
        card = cards.get(p["id"], {})
        post["image"] = card.get("image")
        post["preview"] = dek(card.get("preview"))
        feed["posts"].append(post)
    out = []
    for cat in categories.values():
        cat["feeds"] = list(cat["feeds"].values())
        out.append(cat)
    return {"categories": out, "feeds": len(stream_feeds), "days": settings.stream_days}


async def stream_line(pool: AsyncConnectionPool, user_id: int) -> dict | None:
    """Home's quiet Stream line: when the Stream last got a post. Never a count (004)."""
    feeds, _ = await _visible_feeds(pool, user_id)
    ids = [f["id"] for f in feeds if f["layer"] == "stream"]
    if not ids:
        return None
    latest = await miniflux_db.recent_posts_per_feed(pool, user_id, ids, per_feed=1)
    newest = max((p["published_at"] for p in latest), default=None)
    return {"latest_at": newest.isoformat() if newest else None}


# ---------------------------------------------------------------- digests (004, 018)

def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def week_start(day: date) -> date:
    """The Sunday that starts `day`'s week."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


# Digests cover `DIGEST_WEEKS` weeks (042), counted from a fixed Sunday so the periods never shift.
PERIOD_ANCHOR = date(2026, 12, 13)


def period_start(day: date, weeks: int) -> date:
    """The Sunday that starts the digest period holding `day`."""
    sunday = week_start(day)
    return sunday - timedelta(weeks=((sunday - PERIOD_ANCHOR).days // 7) % weeks)


def period_bounds(start: date, weeks: int, tz: ZoneInfo) -> tuple[datetime, datetime]:
    return (datetime.combine(start, time(0), tzinfo=tz),
            datetime.combine(start + timedelta(weeks=weeks), time(0), tzinfo=tz))


def period_label(start: date, weeks: int) -> str:
    """Its dates: "Dec 13–26", or "Nov 29–Dec 12" across a month (042)."""
    last = start + timedelta(weeks=weeks, days=-1)
    if last.month == start.month:
        return f"{start.strftime('%b')} {start.day}–{last.day}"
    return f"{start.strftime('%b')} {start.day}–{last.strftime('%b')} {last.day}"


async def digests(pool: AsyncConnectionPool, user_id: int, tz_name: str | None, now: datetime | None = None,
                  weeks: int = 2) -> dict:
    """Every digest period with posts, newest first, and the categories with posts in it. The API
    still calls a period a "week": its key is the Sunday it starts on."""
    tz = zone(tz_name)
    now = now or datetime.now(timezone.utc)
    current = period_start(now.astimezone(tz).date(), weeks)
    feeds, _ = await _visible_feeds(pool, user_id)
    ids = [f["id"] for f in feeds if f["layer"] in DIGEST_LAYERS]
    rows = await miniflux_db.digest_weeks(pool, user_id, ids, tz.key, now - timedelta(days=HISTORY_DAYS))
    totals: dict[tuple[date, int], dict] = {}  # the database counts by week; add the weeks up by period
    for r in rows:
        key = (period_start(r["week"], weeks), r["category_id"])
        t = totals.setdefault(key, {"title": r["category_title"], "posts": 0, "newest": r["newest"]})
        t["posts"] += r["posts"]
        t["newest"] = max(t["newest"], r["newest"])
    opens = await digest_opens(pool)
    periods: dict[date, list[dict]] = {}
    for (start, category_id), t in totals.items():
        opened_at = opens.get((category_id, start))
        # Read once opened (032). The current period is still filling up: a post fetched since makes it unread.
        read = opened_at is not None and (start != current or opened_at >= t["newest"])
        periods.setdefault(start, []).append(
            {"category_id": category_id, "title": t["title"], "posts": t["posts"], "read": read})
    return {"weeks": [
        {"week": start.isoformat(), "label": period_label(start, weeks), "partial": start == current,
         "categories": sorted(cats, key=lambda c: c["title"].lower())}
        for start, cats in sorted(periods.items(), reverse=True)
    ]}


async def digest_opens(pool: AsyncConnectionPool) -> dict[tuple[int, date], datetime]:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT category_id, week, opened_at FROM niceflux.digest_opens")
        return {(r["category_id"], r["week"]): r["opened_at"] for r in await cur.fetchall()}


async def open_digest(pool: AsyncConnectionPool, category_id: int, week: date, now: datetime | None = None,
                      weeks: int = 2) -> None:
    """Record that a digest was opened, so the list shows it as read (032)."""
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO niceflux.digest_opens (category_id, week, opened_at) VALUES (%s, %s, %s) "
            "ON CONFLICT (category_id, week) DO UPDATE SET opened_at = EXCLUDED.opened_at",
            (category_id, period_start(week, weeks), now or datetime.now(timezone.utc)),
        )


async def digest(pool: AsyncConnectionPool, user_id: int, tz_name: str | None, category_id: int,
                 week: date | None, now: datetime | None = None, weeks: int = 2) -> dict | None:
    """One category's digest for the period holding `week` (default: the current one), grouped by
    blog. None if the category doesn't exist."""
    tz = zone(tz_name)
    now = now or datetime.now(timezone.utc)
    current = period_start(now.astimezone(tz).date(), weeks)
    start_day = period_start(week, weeks) if week else current
    feeds, _ = await _visible_feeds(pool, user_id)
    in_category = [f for f in feeds if f["category_id"] == category_id and f["layer"] in DIGEST_LAYERS]
    category = next((f["category_title"] for f in await miniflux_db.feeds(pool, user_id)
                     if f["category_id"] == category_id), None)
    if category is None:
        return None
    start, end = period_bounds(start_day, weeks, tz)
    titles = {f["id"]: f["title"] for f in in_category}
    posts = await miniflux_db.posts_since(pool, user_id, list(titles), start, until=end)
    blogs: dict[int, dict] = {}
    for p in posts:  # newest first, so blogs come out by their newest post
        blog = blogs.setdefault(p["feed_id"], {"feed_id": p["feed_id"], "title": titles[p["feed_id"]], "posts": []})
        blog["posts"].append(post_json(p))
    # A thumbnail per story (037) and the start of its text (040), as on Home's Faves cards.
    cards = await miniflux_db.post_cards(pool, user_id, [p["id"] for b in blogs.values() for p in b["posts"]])
    for blog in blogs.values():
        for post in blog["posts"]:
            card = cards.get(post["id"], {})
            post["image"] = card.get("image")
            post["preview"] = dek(card.get("preview"))
    return {
        "category_id": category_id, "category": category, "week": start_day.isoformat(),
        "label": period_label(start_day, weeks), "range": period_label(start_day, weeks),
        "partial": start_day == current,
        "blogs": list(blogs.values()),
    }


def dek(preview: str | None, cut_at: int = 300) -> str:
    """The start of a post's text (040). `post_cards` sends its first `cut_at` characters with tags
    stripped; decode entities, and if it was cut, end on a whole word with an ellipsis."""
    raw = preview or ""
    text = " ".join(html.unescape(raw).split())
    if len(raw) < cut_at:
        return text
    head, _, _ = text.rpartition(" ")
    return (head if len(head) > cut_at * 2 // 3 else text).rstrip(" ,;:.—-") + "…"


# ---------------------------------------------------------------- History (034)

HISTORY_PAGE = 20
HISTORY_WINDOW_DAYS = 60


async def history(pool: AsyncConnectionPool, user_id: int, offset: int = 0, now: datetime | None = None) -> dict:
    """Posts you read one at a time, newest first, a page at a time: not bulk reads or dismisses."""
    now = now or datetime.now(timezone.utc)
    feeds, _ = await _visible_feeds(pool, user_id)
    titles = {f["id"]: f["title"] for f in feeds}
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT entry_id FROM niceflux.post_state WHERE dismissed_at IS NOT NULL")
        dismissed = [r["entry_id"] for r in await cur.fetchall()]
    rows = await miniflux_db.recent_reads(pool, user_id, list(titles), BULK_READ_MIN,
                                          now - timedelta(days=HISTORY_WINDOW_DAYS), dismissed,
                                          HISTORY_PAGE + 1, offset)
    return {
        "posts": [{"id": r["id"], "feed_id": r["feed_id"], "feed_title": titles[r["feed_id"]],
                   "title": r["title"], "read_at": r["changed_at"].isoformat()} for r in rows[:HISTORY_PAGE]],
        "more": len(rows) > HISTORY_PAGE,
    }


# ---------------------------------------------------------------- blog page

async def blog(pool: AsyncConnectionPool, user_id: int, feed_id: int) -> dict | None:
    feed = next((f for f in await miniflux_db.feeds(pool, user_id) if f["id"] == feed_id), None)
    if feed is None:
        return None
    layers = await feed_layers(pool)
    posts = await miniflux_db.feed_posts(pool, user_id, feed_id)
    kinds = await read_kinds(pool, user_id)
    states = await post_states(pool, [p["id"] for p in posts])
    counted = Counter(kinds.get(p["id"], "unread") for p in posts)
    recent = [kinds.get(p["id"], "unread") for p in posts[:CURATE_RECENT_POSTS]]
    out = []
    for p in posts:
        post = post_json(p)
        post["how"] = kinds.get(p["id"], "unread")
        post["rating"] = (states.get(p["id"]) or {}).get("rating")
        out.append(post)
    return {
        "feed_id": feed_id, "title": feed["title"], "category": feed["category_title"],
        "site_url": feed["site_url"], "layer": layers.get(feed_id, "following"), "hidden": feed["hidden"],
        "stats": {
            "posts": len(posts), "read": counted["read"], "bulk": counted["bulk"],
            "dismissed": counted["dismissed"], "recent": len(recent), "recent_read": recent.count("read"),
        },
        "posts": out,
    }


# ---------------------------------------------------------------- Curate

async def curate(pool: AsyncConnectionPool, user_id: int, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    layers = await feed_layers(pool)
    feeds = await miniflux_db.feeds(pool, user_id)
    ids = [f["id"] for f in feeds]
    recent = await miniflux_db.recent_posts_per_feed(pool, user_id, ids, per_feed=CURATE_RECENT_POSTS)
    counts = {r["feed_id"]: r for r in await miniflux_db.post_counts(pool, user_id, now - timedelta(days=VOLUME_DAYS))}
    kinds = await read_kinds(pool, user_id)
    by_feed: dict[int, list[dict]] = {}
    for p in recent:
        by_feed.setdefault(p["feed_id"], []).append(p)
    rows = []
    for f in feeds:
        posts = by_feed.get(f["id"], [])
        rows.append({
            "feed_id": f["id"], "title": f["title"], "category": f["category_title"],
            "layer": layers.get(f["id"], "following"), "hidden": f["hidden"],
            "last_post_at": posts[0]["published_at"].isoformat() if posts else None,
            "posts_30d": counts.get(f["id"], {}).get("recent", 0),
            "recent": len(posts),
            "recent_read": sum(1 for p in posts if kinds.get(p["id"]) == "read"),
            # The tier list's five squares (036), newest first, as in the feed strip (023).
            "squares": [kinds.get(p["id"], "unread") if p["status"] == "read" else "unread" for p in posts[:5]],
        })
    return {"feeds": rows}
