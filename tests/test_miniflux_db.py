"""Reading Miniflux's tables (design.md §5.1)."""

import pytest

from niceflux import miniflux_db

from conftest import ago


async def test_feeds_marks_hidden_by_feed_or_category(pool, miniflux):
    me = miniflux.user()
    shown = miniflux.category(me, "Blogs")
    hidden_cat = miniflux.category(me, "Noise", hidden=True)
    plain = miniflux.feed(me, shown, "Plain")
    hidden_feed = miniflux.feed(me, shown, "Hidden feed", hidden=True)
    in_hidden_cat = miniflux.feed(me, hidden_cat, "In a hidden category")

    feeds = {f["id"]: f for f in await miniflux_db.feeds(pool, me)}

    assert feeds[plain]["hidden"] is False
    assert feeds[hidden_feed]["hidden"] is True
    assert feeds[in_hidden_cat]["hidden"] is True
    assert feeds[plain]["category_title"] == "Blogs"


async def test_recent_posts_per_feed(pool, miniflux):
    me, other = miniflux.user("me"), miniflux.user("other")
    cat = miniflux.category(me)
    busy = miniflux.feed(me, cat, "Busy")
    rare = miniflux.feed(me, cat, "Rare")
    cleaned = miniflux.feed(me, cat, "Nothing left")  # Miniflux cleaned up all its posts (013)
    for days in (1, 2, 3, 4, 5):
        miniflux.entry(me, busy, title=f"busy {days}", published=ago(days=days))
    miniflux.entry(me, rare, title="rare", published=ago(days=150), status="read")
    theirs = miniflux.feed(other, miniflux.category(other), "Theirs")
    miniflux.entry(other, theirs)

    posts = await miniflux_db.recent_posts_per_feed(pool, me, [busy, rare, cleaned, theirs], per_feed=3)

    assert [p["title"] for p in posts if p["feed_id"] == busy] == ["busy 1", "busy 2", "busy 3"]
    assert [(p["title"], p["status"]) for p in posts if p["feed_id"] == rare] == [("rare", "read")]
    assert not [p for p in posts if p["feed_id"] in (cleaned, theirs)]


async def test_feed_posts_and_posts_since(pool, miniflux):
    me = miniflux.user()
    cat = miniflux.category(me)
    a, b = miniflux.feed(me, cat, "A"), miniflux.feed(me, cat, "B")
    miniflux.entry(me, a, title="a new", published=ago(days=1))
    miniflux.entry(me, a, title="a old", published=ago(days=10))
    miniflux.entry(me, b, title="b new", published=ago(days=2))

    assert [p["title"] for p in await miniflux_db.feed_posts(pool, me, a)] == ["a new", "a old"]
    since = await miniflux_db.posts_since(pool, me, [a, b], ago(days=7))
    assert [p["title"] for p in since] == ["a new", "b new"]
    window = await miniflux_db.posts_since(pool, me, [a, b], ago(days=7), until=ago(days=1, hours=12))
    assert [p["title"] for p in window] == ["b new"]


async def test_schema_version_and_schema_changed(pool, miniflux):
    assert await miniflux_db.schema_version(pool) in miniflux_db.SUPPORTED_SCHEMA_VERSIONS

    miniflux.conn.execute("ALTER TABLE public.feeds RENAME COLUMN hide_globally TO hidden_everywhere")
    with pytest.raises(miniflux_db.SchemaChanged, match="hide_globally"):
        await miniflux_db.feeds(pool, miniflux.user())
