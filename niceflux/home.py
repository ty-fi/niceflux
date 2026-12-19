"""Home's data (design.md §4.2, decisions 003 and 004)."""

from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool

from . import miniflux_db
from .config import Settings
from .layers import feed_layers


def _post(p: dict) -> dict:
    return {
        "id": p["id"], "feed_id": p["feed_id"], "title": p["title"], "url": p["url"],
        "reading_time": p["reading_time"], "published_at": p["published_at"].isoformat(),
        "read": p["status"] == "read",
    }


async def build_home(pool: AsyncConnectionPool, settings: Settings, user_id: int,
                     now: datetime | None = None) -> dict:
    """Faves blogs with their unread recent posts, then Following, one line per blog.

    - A Faves blog shows its unread posts among its FAVES_RECENT_POSTS newest, if Miniflux fetched
      them within FAVES_DAYS. With none, it drops into Following, marked as a fave (★).
    - Following: blogs with an unread post among their newest few first, each showing and sorted by
      its newest unread post (043); then the rest (shown faded), each by its newest post. Blogs with
      no posts left in Miniflux's window go last.
    - Hidden, Paused, Background and Stream feeds aren't on Home.
    """
    now = now or datetime.now(timezone.utc)
    layers = await feed_layers(pool)
    feeds = [f for f in await miniflux_db.feeds(pool, user_id)
             if not f["hidden"] and layers.get(f["id"]) in ("faves", "following")]
    recent = await miniflux_db.recent_posts_per_feed(
        pool, user_id, [f["id"] for f in feeds], per_feed=settings.faves_recent_posts)
    by_feed: dict[int, list[dict]] = {}
    for post in recent:
        by_feed.setdefault(post["feed_id"], []).append(post)

    faves_cutoff = now - timedelta(days=settings.faves_days)
    faves, following = [], []
    for feed in feeds:
        posts = by_feed.get(feed["id"], [])  # newest first
        latest = posts[0] if posts else None
        if layers[feed["id"]] == "faves":
            showing = [p for p in posts if p["status"] == "unread" and p["created_at"] >= faves_cutoff]
            if showing:
                faves.append({
                    "feed_id": feed["id"], "title": feed["title"],
                    "latest_at": latest["published_at"].isoformat(),
                    "posts": [_post(p) for p in showing],
                })
                continue
        # The line's post: the newest unread one, or the newest if all are read (043).
        shown = next((p for p in posts if p["status"] == "unread"), latest)
        following.append({
            "feed_id": feed["id"], "title": feed["title"],
            "fave": layers[feed["id"]] == "faves",
            "unread": any(p["status"] == "unread" for p in posts),
            "latest": _post(shown) if shown else None,
            "recent": [_post(p) for p in posts],  # newest first, shown when the line is opened (035)
        })

    faves.sort(key=lambda b: b["latest_at"], reverse=True)

    # Faves posts are drawn as Nextflux's own cards (024): add a text preview and an image.
    cards = await miniflux_db.post_cards(pool, user_id, [p["id"] for b in faves for p in b["posts"]])
    for blog in faves:
        for post in blog["posts"]:
            extra = cards.get(post["id"], {})
            post["feed_title"] = blog["title"]
            post["preview"] = html.unescape(extra.get("preview") or "").strip()
            post["image"] = extra.get("image")
    following.sort(key=lambda b: (
        b["latest"] is None,
        not b["unread"],
        -(datetime.fromisoformat(b["latest"]["published_at"]).timestamp() if b["latest"] else 0),
        b["title"].lower(),
    ))
    return {"faves": faves, "following": following}
