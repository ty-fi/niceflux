"""The Stream, digests, blog pages, Curate, unsubscribing and Talking about (design.md §4.5–4.9)."""

from datetime import date, datetime, timezone

from niceflux import views
from niceflux.sync import sync_feeds

from conftest import FakeMiniflux, ago, sign_in


def set_layer(miniflux, feed_id, layer):
    miniflux.conn.execute("UPDATE niceflux.feeds SET layer = %s WHERE miniflux_feed_id = %s", (layer, feed_id))


def test_stream_shows_recent_posts_from_stream_feeds_by_category(miniflux, make_app):
    me = miniflux.user()
    news = miniflux.category(me, "News")
    tech = miniflux.category(me, "Tech")
    wire = miniflux.feed(me, news, "Wire Desk")
    ledger = miniflux.feed(me, news, "Ledger")
    gadget = miniflux.feed(me, tech, "Gadget Hourly")
    quiet = miniflux.feed(me, tech, "Quiet Wire")
    blog = miniflux.feed(me, news, "A Blog")
    fresh = miniflux.entry(me, wire, title="fresh", published=ago(hours=2))
    miniflux.entry(me, wire, title="read one", published=ago(days=5), status="read")
    miniflux.entry(me, ledger, title="ledger", published=ago(hours=1))
    miniflux.entry(me, gadget, title="gadget", published=ago(hours=3))
    miniflux.entry(me, quiet, title="too old", published=ago(days=8))  # past STREAM_DAYS (7, 041)
    miniflux.entry(me, blog, title="not stream", published=ago(minutes=5))
    client = make_app(FakeMiniflux(me))
    sign_in(client)
    for feed in (wire, ledger, gadget, quiet):
        set_layer(miniflux, feed, "stream")

    data = client.get("/niceflux/api/stream").json()
    assert data["days"] == 7 and data["feeds"] == 4
    assert [c["title"] for c in data["categories"]] == ["News", "Tech"]  # by newest post
    news_cat = data["categories"][0]
    assert [f["title"] for f in news_cat["feeds"]] == ["Ledger", "Wire Desk"]
    assert [(p["title"], p["read"]) for p in news_cat["feeds"][1]["posts"]] == [("fresh", False), ("read one", True)]
    assert news_cat["feeds"][1]["posts"][0]["id"] == fresh
    assert {"image", "preview"} <= set(news_cat["feeds"][1]["posts"][0])
    assert [f["title"] for f in data["categories"][1]["feeds"]] == ["Gadget Hourly"]  # Quiet Wire: nothing in the window


async def test_digests_cover_two_weeks_sunday_to_saturday_in_the_users_timezone(pool, miniflux):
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
    assert [(w["label"], w["week"], w["partial"], [(c["title"], c["posts"]) for c in w["categories"]]) for w in weeks] == [
        ("Dec 13–26", "2026-12-13", True, [("Making", 1), ("Science", 1)]),
        ("Nov 29–Dec 12", "2026-11-29", False, [("Science", 2)]),
    ]
    weekly = (await views.digests(pool, me, "America/Denver", now=now, weeks=1))["weeks"]  # DIGEST_WEEKS=1
    assert [w["label"] for w in weekly] == ["Dec 13–19", "Dec 6–12", "Nov 29–Dec 5"]

    this = await views.digest(pool, me, "America/Denver", science, None, now=now)
    assert this["range"] == "Dec 13–26" and this["partial"] is True and this["week"] == "2026-12-13"
    assert [(b["title"], [p["title"] for p in b["posts"]]) for b in this["blogs"]] == [
        ("Petri Notes", ["Sunday 1am Denver"])]
    last = await views.digest(pool, me, "America/Denver", science, date(2026, 12, 9), now=now)
    assert last["range"] == "Nov 29–Dec 12" and last["partial"] is False
    assert [p["title"] for p in last["blogs"][0]["posts"]] == ["Saturday 11pm Denver", "weeks ago"]
    assert await views.digest(pool, me, "America/Denver", 999, None, now=now) is None


async def test_a_digest_is_read_once_opened_and_the_current_one_again_when_posts_arrive(pool, miniflux):
    me = miniflux.user()
    science = miniflux.category(me, "Science")
    a = miniflux.feed(me, science, "Petri Notes")
    await sync_feeds(pool, me)
    utc = lambda *args: datetime(*args, tzinfo=timezone.utc)  # noqa: E731
    now = utc(2026, 12, 16, 18)
    miniflux.entry(me, a, published=utc(2026, 12, 15, 12))  # this period, Dec 13–26
    miniflux.entry(me, a, published=utc(2026, 12, 8, 12))   # the last, Nov 29–Dec 12

    def read_flags(data):
        return [(w["label"], [c["read"] for c in w["categories"]]) for w in data["weeks"]]

    assert read_flags(await views.digests(pool, me, None, now=now)) == [("Dec 13–26", [False]), ("Nov 29–Dec 12", [False])]
    await views.open_digest(pool, science, date(2026, 12, 13), now=now)
    await views.open_digest(pool, science, date(2026, 12, 2), now=now)  # any day of the period
    assert read_flags(await views.digests(pool, me, None, now=now)) == [("Dec 13–26", [True]), ("Nov 29–Dec 12", [True])]

    later = utc(2026, 12, 17, 9)
    miniflux.entry(me, a, published=utc(2026, 12, 16, 20), created=later)                  # new this period
    miniflux.entry(me, a, published=utc(2026, 12, 10, 12), created=later)                  # late, the last
    assert read_flags(await views.digests(pool, me, None, now=later)) == [("Dec 13–26", [False]), ("Nov 29–Dec 12", [True])]


def test_digest_endpoints(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me, "Science")
    feed = miniflux.feed(me, cat, "Petri Notes")
    miniflux.entry(me, feed, published=ago(hours=1))
    fake = FakeMiniflux(me)
    fake.timezone = "Not/AZone"  # falls back to UTC
    client = make_app(fake)
    sign_in(client)

    weeks = client.get("/niceflux/api/digests").json()["weeks"]
    assert weeks[0]["partial"] is True
    digest = client.get(f"/niceflux/api/digests/{cat}?week={weeks[0]['week']}").json()
    assert digest["blogs"][0]["title"] == "Petri Notes"
    assert "image" in digest["blogs"][0]["posts"][0]  # a thumbnail, when the post has one (037)
    assert "preview" in digest["blogs"][0]["posts"][0]  # the start of its text (040)
    assert client.get("/niceflux/api/digests/999").status_code == 404
    assert weeks[0]["categories"][0]["read"] is False
    assert client.post(f"/niceflux/api/digests/{cat}/opened?week={weeks[0]['week']}").status_code == 200
    assert client.get("/niceflux/api/digests").json()["weeks"][0]["categories"][0]["read"] is True


def test_feed_strip_counts_how_posts_were_read(miniflux, make_app):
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

    strip = client.get(f"/niceflux/api/feeds/{feed}").json()
    assert strip["stats"] == {"posts": 6, "read": 1, "bulk": 3, "dismissed": 1, "recent": 6, "recent_read": 1}
    assert strip["squares"] == ["read", "bulk", "bulk", "bulk", "dismissed", "unread"]  # newest first
    assert strip["layer"] == "following" and strip["title"] == "Halfway Proof" and "posts" not in strip
    assert client.get("/niceflux/api/feeds/999").status_code == 404
    assert read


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

    row = next(f for f in client.get("/niceflux/api/curate").json()["feeds"] if f["feed_id"] == feed)
    assert (row["posts_30d"], row["recent"], row["recent_read"]) == (1, 2, 1)
    assert row["squares"] == ["read", "unread"]  # the tier list's squares, newest first (036)

    miniflux.delete_feed(other)  # what Miniflux does when the DELETE arrives
    assert client.delete(f"/niceflux/api/feeds/{other}").status_code == 200
    assert ("DELETE", f"/v1/feeds/{other}", None) in fake.writes()
    gone = miniflux.conn.execute("SELECT gone_at IS NOT NULL FROM niceflux.feeds WHERE miniflux_feed_id = %s",
                                 (other,)).fetchone()
    assert gone == (True,)


async def test_history_lists_one_at_a_time_reads_newest_first(pool, miniflux):
    me = miniflux.user()
    cat = miniflux.category(me)
    a = miniflux.feed(me, cat, "Petri Notes")
    hidden = miniflux.feed(me, miniflux.category(me, "Hidden", hidden=True), "Kept out")
    await sync_feeds(pool, me)
    first = miniflux.entry(me, a, title="read first", status="read", changed=ago(hours=5))
    second = miniflux.entry(me, a, title="read second", status="read", changed=ago(hours=1))
    miniflux.entry(me, a, title="unread")
    bulk_at = ago(hours=2)
    for i in range(3):
        miniflux.entry(me, a, title=f"bulk {i}", status="read", changed=bulk_at)
    dismissed = miniflux.entry(me, a, title="dismissed", status="read", changed=ago(hours=3))
    miniflux.conn.execute("INSERT INTO niceflux.post_state (entry_id, feed_id, dismissed_at) VALUES (%s, %s, now())",
                          (dismissed, a))
    miniflux.entry(me, hidden, title="hidden feed", status="read", changed=ago(hours=1))
    miniflux.entry(me, a, title="too old", status="read", changed=ago(days=90))

    data = await views.history(pool, me)
    assert [(p["id"], p["title"], p["feed_title"]) for p in data["posts"]] == [
        (second, "read second", "Petri Notes"), (first, "read first", "Petri Notes")]
    assert data["more"] is False


async def test_history_pages(pool, miniflux):
    me = miniflux.user()
    a = miniflux.feed(me, miniflux.category(me), "A")
    await sync_feeds(pool, me)
    for i in range(views.HISTORY_PAGE + 3):
        miniflux.entry(me, a, title=f"p{i}", status="read", changed=ago(minutes=i + 1))
    page1 = await views.history(pool, me)
    page2 = await views.history(pool, me, offset=views.HISTORY_PAGE)
    assert len(page1["posts"]) == views.HISTORY_PAGE and page1["more"] is True
    assert [p["title"] for p in page2["posts"]] == [f"p{i}" for i in range(views.HISTORY_PAGE, views.HISTORY_PAGE + 3)]
    assert page2["more"] is False


def test_feed_icons_come_from_miniflux_and_are_cached(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    feed = miniflux.feed(me, cat, "A")
    bare = miniflux.feed(me, cat, "B")
    fake = FakeMiniflux(me)
    fake.icons[feed] = {"id": 1, "mime_type": "image/png", "data": "image/png;base64,iVBORw0KGgo="}
    client = make_app(fake)
    sign_in(client)

    resp = client.get(f"/niceflux/api/feeds/{feed}/icon")
    assert resp.status_code == 200 and resp.headers["content-type"] == "image/png"
    assert resp.content == b"\x89PNG\r\n\x1a\n"
    assert client.get(f"/niceflux/api/feeds/{bare}/icon").status_code == 404
    client.get(f"/niceflux/api/feeds/{feed}/icon")
    assert sum(1 for c in fake.calls if c[1] == f"/v1/feeds/{feed}/icon") == 1  # cached


def test_dek_ends_on_a_whole_word():
    from niceflux.views import dek
    assert dek(None) == ""
    assert dek("  Fish &amp; chips,   tonight ") == "Fish & chips, tonight"
    cut = ("word " * 60)[:300]
    assert dek(cut).endswith("word…") and len(dek(cut)) < 300


def test_digest_periods_are_fixed_two_week_spans():
    from niceflux.views import period_label, period_start
    assert period_start(date(2026, 12, 26), 2) == date(2026, 12, 13)  # the second Saturday
    assert period_start(date(2026, 12, 27), 2) == date(2026, 12, 27)
    assert period_start(date(2026, 12, 12), 2) == date(2026, 11, 29)  # before the anchor
    assert period_start(date(2026, 12, 16), 1) == date(2026, 12, 13)
    assert period_label(date(2026, 12, 27), 2) == "Dec 27–Jan 9"
    assert period_label(date(2026, 11, 15), 2) == "Nov 15–28"
