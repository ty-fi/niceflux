"""Home (design.md §4.2), the reader, layers and the manual sync."""

from niceflux.content import clean

from conftest import FakeMiniflux, ago, sign_in


def set_layer(miniflux, feed_id, layer):
    miniflux.conn.execute("UPDATE niceflux.feeds SET layer = %s WHERE miniflux_feed_id = %s", (layer, feed_id))


def finish_setup(miniflux):
    miniflux.conn.execute("INSERT INTO niceflux.state VALUES ('setup_done_at', now()::text)")


def test_home_layout(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    fave = miniflux.feed(me, cat, "Pell's Almanac")
    caught_up = miniflux.feed(me, cat, "Halfway Proof")
    stale = miniflux.feed(me, cat, "Old Fave")
    unread = miniflux.feed(me, cat, "Tidepool Letters")
    read = miniflux.feed(me, cat, "Overgrown Index")
    empty = miniflux.feed(me, cat, "Quiet Blog")
    for name in ("Background", "Stream", "Paused"):
        set_feed = miniflux.feed(me, cat, name)
        miniflux.entry(me, set_feed)
    hidden = miniflux.feed(me, cat, "Hidden", hidden=True)
    miniflux.entry(me, hidden)

    newest = miniflux.entry(me, fave, title="Lighthouses", published=ago(hours=2))
    miniflux.entry(me, fave, title="Fog signals", published=ago(hours=5))
    miniflux.entry(me, fave, title="Already read", published=ago(hours=6), status="read")
    miniflux.entry(me, fave, title="Fourth, too old for the 3 newest", published=ago(hours=7))
    miniflux.entry(me, caught_up, title="A lemma", published=ago(days=1), status="read")
    miniflux.entry(me, stale, title="Unread but fetched 9 days ago", published=ago(days=9))
    miniflux.entry(me, unread, title="Anemones", published=ago(days=3))
    miniflux.entry(me, read, title="Bookmarks", published=ago(hours=1), status="read")

    client = make_app(FakeMiniflux(me))
    for feed_id, layer in ((fave, "faves"), (caught_up, "faves"), (stale, "faves")):
        set_layer(miniflux, feed_id, layer)
    for name, layer in (("Background", "background"), ("Stream", "stream"), ("Paused", "paused")):
        feed_id = miniflux.conn.execute("SELECT id FROM public.feeds WHERE title = %s", (name,)).fetchone()[0]
        set_layer(miniflux, feed_id, layer)
    finish_setup(miniflux)
    sign_in(client)

    home = client.get("/api/home").json()

    assert [(b["title"], [p["title"] for p in b["posts"]]) for b in home["faves"]] == [
        ("Pell's Almanac", ["Lighthouses", "Fog signals"])]
    assert home["faves"][0]["posts"][0]["id"] == newest
    assert [(b["title"], b["fave"], b["unread"]) for b in home["following"]] == [
        ("Tidepool Letters", False, True),   # blogs with unread posts first, by latest post
        ("Old Fave", True, True),            # unread, but fetched before FAVES_DAYS: not in Faves
        ("Overgrown Index", False, False),   # then the rest by latest post
        ("Halfway Proof", True, False),      # a caught-up fave drops in here, marked ★
        ("Quiet Blog", False, False),        # nothing left in Miniflux's window: last
    ]
    titles = [b["title"] for b in home["following"]]
    assert {"Background", "Stream", "Paused", "Hidden"}.isdisjoint(titles)
    assert home["following"][-1]["latest"] is None
    assert home["needs_setup"] is False and home["synced_at"]


def test_reader_content_is_cleaned_and_links_to_nextflux(miniflux, make_app):
    me = miniflux.user()
    fake = FakeMiniflux(me)
    fake.entries[7] = {
        "id": 7, "feed_id": 3, "status": "unread", "title": "Hi", "url": "https://blog.example/hi",
        "published_at": "2026-12-16T10:00:00Z", "reading_time": 4, "feed": {"title": "Blog"},
        "content": '<p onclick="x()">Hello <script>alert(1)</script><img src="http://miniflux/proxy/abc"></p>',
    }
    client = make_app(fake, nextflux_url="https://nextflux.example")
    sign_in(client)

    post = client.get("/api/posts/7/content").json()
    assert "script" not in post["content"] and "onclick" not in post["content"]
    assert 'src="http://miniflux/proxy/abc"' in post["content"]
    assert post["summary_only"] is True
    assert post["nextflux_url"] == "https://nextflux.example/feed/3/article/7"
    assert client.get("/api/posts/8/content").status_code == 404


def test_clean_keeps_reading_markup():
    html = '<figure><img src="https://x/a.png" alt="a"><figcaption>c</figcaption></figure><pre><code>x</code></pre>'
    assert clean(html) == html
    assert 'rel="noopener noreferrer"' in clean('<a href="https://x">x</a>')
    assert "javascript" not in clean('<a href="javascript:alert(1)">x</a>')


def test_mark_read_goes_to_miniflux(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    client = make_app(fake)
    sign_in(client)
    assert client.post("/api/posts/read", json={"entry_ids": [5]}).status_code == 200
    assert fake.writes() == [("PUT", "/v1/entries", {"entry_ids": [5], "status": "read"})]


def test_layer_changes_pause_and_resume_in_miniflux(miniflux, make_app):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "A")
    fake = FakeMiniflux(me)
    client = make_app(fake)
    sign_in(client)

    assert client.put(f"/api/feeds/{feed}/layer", json={"layer": "faves"}).json()["previous"] == "following"
    client.put(f"/api/feeds/{feed}/layer", json={"layer": "paused"})
    client.put(f"/api/feeds/{feed}/layer", json={"layer": "faves"})

    assert fake.writes() == [("PUT", f"/v1/feeds/{feed}", {"disabled": True}),
                             ("PUT", f"/v1/feeds/{feed}", {"disabled": False})]
    row = miniflux.conn.execute(
        "SELECT layer, layer_source FROM niceflux.feeds WHERE miniflux_feed_id = %s", (feed,)).fetchone()
    assert row == ("faves", "manual")
    assert client.put(f"/api/feeds/{feed}/layer", json={"layer": "front"}).status_code == 422
    assert client.put("/api/feeds/999/layer", json={"layer": "faves"}).status_code == 404


def test_manual_sync_asks_miniflux_at_most_once_a_minute(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    client = make_app(fake)
    sign_in(client)

    assert client.post("/api/sync").json()["refreshed"] is True
    assert client.post("/api/sync").json()["refreshed"] is False
    assert [c for c in fake.writes() if c[1] == "/v1/feeds/refresh"] == [("PUT", "/v1/feeds/refresh", None)]


def test_curate_lists_every_feed_with_layer_and_hidden_flag(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    a = miniflux.feed(me, cat, "A")
    h = miniflux.feed(me, cat, "H", hidden=True)
    miniflux.entry(me, a)
    client = make_app(FakeMiniflux(me))
    sign_in(client)

    feeds = {f["feed_id"]: f for f in client.get("/api/curate").json()["feeds"]}
    assert feeds[a]["layer"] == "following" and feeds[a]["last_post_at"]
    assert feeds[h]["hidden"] is True and feeds[h]["last_post_at"] is None
