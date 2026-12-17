"""The Stream, digests, blog pages, Curate, unsubscribing and Talking about (design.md §4.5–4.9)."""

from datetime import date, datetime, timezone

import httpx

from niceflux import views
from niceflux.sync import sync_feeds

from conftest import FakeMiniflux, ago, sign_in


def set_layer(miniflux, feed_id, layer):
    miniflux.conn.execute("UPDATE niceflux.feeds SET layer = %s WHERE miniflux_feed_id = %s", (layer, feed_id))


def test_stream_shows_recent_posts_from_stream_feeds(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    wire = miniflux.feed(me, cat, "Wire Desk")
    blog = miniflux.feed(me, cat, "A Blog")
    fresh = miniflux.entry(me, wire, title="fresh", published=ago(hours=2))
    miniflux.entry(me, wire, title="read one", published=ago(hours=3), status="read")
    miniflux.entry(me, wire, title="too old", published=ago(days=3))
    miniflux.entry(me, blog, title="not stream", published=ago(hours=1))
    client = make_app(FakeMiniflux(me))
    sign_in(client)
    set_layer(miniflux, wire, "stream")

    data = client.get("/api/stream").json()
    assert [(p["title"], p["read"], p["feed_title"]) for p in data["posts"]] == [
        ("fresh", False, "Wire Desk"), ("read one", True, "Wire Desk")]
    assert data["posts"][0]["id"] == fresh
    assert client.get("/api/home").json()["stream"]["latest_at"]


async def test_digest_weeks_run_sunday_to_saturday_in_the_users_timezone(pool, miniflux):
    me = miniflux.user()
    science = miniflux.category(me, "Science")
    making = miniflux.category(me, "Making")
    a = miniflux.feed(me, science, "Petri Notes")
    b = miniflux.feed(me, making, "Sawdust")
    wire = miniflux.feed(me, science, "Wire")
    paused = miniflux.feed(me, science, "Paused")
    await sync_feeds(pool, me)
    set_layer(miniflux, wire, "stream")
    set_layer(miniflux, paused, "paused")
    set_layer(miniflux, b, "background")  # background feeds are in digests

    utc = lambda *args: datetime(*args, tzinfo=timezone.utc)  # noqa: E731
    now = utc(2026, 12, 16, 18)                                  # Wednesday
    miniflux.entry(me, a, title="Sunday 1am Denver", published=utc(2026, 12, 13, 8))
    miniflux.entry(me, a, title="Saturday 11pm Denver", published=utc(2026, 12, 13, 6))
    miniflux.entry(me, b, title="this week too", published=utc(2026, 12, 15, 12))
    miniflux.entry(me, a, title="weeks ago", published=utc(2026, 12, 2, 12))
    miniflux.entry(me, wire, title="stream, left out", published=utc(2026, 12, 15, 12))
    miniflux.entry(me, paused, title="paused, left out", published=utc(2026, 12, 15, 12))

    weeks = (await views.digests(pool, me, "America/Denver", now=now))["weeks"]
    assert [(w["label"], w["week"], [(c["title"], c["posts"]) for c in w["categories"]]) for w in weeks] == [
        ("This week", "2026-12-13", [("Making", 1), ("Science", 1)]),
        ("Last week", "2026-12-06", [("Science", 1)]),
        ("Week of Nov 29", "2026-11-29", [("Science", 1)]),
    ]

    this = await views.digest(pool, me, "America/Denver", science, None, now=now)
    assert this["label"] == "This week" and this["partial"] is True and this["range"] == "Dec 13 – Dec 19"
    assert [(b["title"], [p["title"] for p in b["posts"]]) for b in this["blogs"]] == [
        ("Petri Notes", ["Sunday 1am Denver"])]
    last = await views.digest(pool, me, "America/Denver", science, date(2026, 12, 9), now=now)
    assert last["label"] == "Last week" and [p["title"] for p in last["blogs"][0]["posts"]] == ["Saturday 11pm Denver"]
    assert await views.digest(pool, me, "America/Denver", 999, None, now=now) is None


def test_digest_endpoints(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me, "Science")
    feed = miniflux.feed(me, cat, "Petri Notes")
    miniflux.entry(me, feed, published=ago(hours=1))
    fake = FakeMiniflux(me)
    fake.timezone = "Not/AZone"  # falls back to UTC
    client = make_app(fake)
    sign_in(client)

    weeks = client.get("/api/digests").json()["weeks"]
    assert weeks[0]["label"] == "This week"
    assert client.get("/api/home").json()["digests"][0]["categories"][0]["title"] == "Science"
    digest = client.get(f"/api/digests/{cat}?week={weeks[0]['week']}").json()
    assert digest["blogs"][0]["title"] == "Petri Notes"
    assert client.get("/api/digests/999").status_code == 404


def test_blog_page_counts_how_posts_were_read(miniflux, make_app):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "Halfway Proof")
    read = miniflux.entry(me, feed, status="read", published=ago(days=1))
    cleared = ago(hours=1)
    for d in (2, 3, 4):
        miniflux.entry(me, feed, status="read", changed=cleared, published=ago(days=d))
    dismissed = miniflux.entry(me, feed, status="read", published=ago(days=5))
    miniflux.entry(me, feed, published=ago(days=6))
    client = make_app(FakeMiniflux(me))
    sign_in(client)
    miniflux.conn.execute("INSERT INTO niceflux.post_state (entry_id, feed_id, dismissed_at) VALUES (%s, %s, now())",
                          (dismissed, feed))

    blog = client.get(f"/api/blogs/{feed}").json()
    assert blog["stats"] == {"posts": 6, "read": 1, "bulk": 3, "dismissed": 1, "recent": 6, "recent_read": 1}
    assert [p["how"] for p in blog["posts"]] == ["read", "bulk", "bulk", "bulk", "dismissed", "unread"]
    assert blog["posts"][0]["id"] == read
    assert client.get("/api/blogs/999").status_code == 404


def test_curate_numbers_and_unsubscribe(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    feed = miniflux.feed(me, cat, "A")
    other = miniflux.feed(me, cat, "B")
    miniflux.entry(me, feed, status="read", published=ago(days=1))
    miniflux.entry(me, feed, published=ago(days=40))
    fake = FakeMiniflux(me)
    client = make_app(fake)
    sign_in(client)

    row = next(f for f in client.get("/api/curate").json()["feeds"] if f["feed_id"] == feed)
    assert (row["posts_30d"], row["recent"], row["recent_read"]) == (1, 2, 1)

    miniflux.delete_feed(other)  # what Miniflux does when the DELETE arrives
    assert client.delete(f"/api/feeds/{other}").status_code == 200
    assert ("DELETE", f"/v1/feeds/{other}", None) in fake.writes()
    gone = miniflux.conn.execute("SELECT gone_at IS NOT NULL FROM niceflux.feeds WHERE miniflux_feed_id = %s",
                                 (other,)).fetchone()
    assert gone == (True,)


def test_talking_about_proxies_linkflux(miniflux, make_app):
    calls = []

    def linkflux(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json=[{"url": "https://x.example/a", "title": None, "domain": "x.example",
                                          "feeds": 3, "feed_titles": ["A", "B", "C"], "last_seen": "2026-12-16"}])

    me = miniflux.user()
    client = make_app(FakeMiniflux(me), http_transport=httpx.MockTransport(linkflux),
                      linkflux_url="http://linkflux:8000")
    sign_in(client)
    assert client.get("/api/session").json()["linkflux"] is True

    links = client.get("/api/talking").json()["links"]
    assert links[0]["title"] == "https://x.example/a" and links[0]["feeds"] == 3
    assert calls[0].startswith("http://linkflux:8000/api/links?days=7")

    plain = make_app(FakeMiniflux(me))
    sign_in(plain)
    assert plain.get("/api/talking").status_code == 404
