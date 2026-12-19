"""Home (design.md §4.2), the reader, layers and the manual sync."""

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
    behind = miniflux.feed(me, cat, "Sawdust")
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
    miniflux.entry(me, behind, title="Finishing oils", published=ago(hours=4), status="read")
    glue = miniflux.entry(me, behind, title="Glue-ups", published=ago(days=4))

    client = make_app(FakeMiniflux(me))
    for feed_id, layer in ((fave, "faves"), (caught_up, "faves"), (stale, "faves")):
        set_layer(miniflux, feed_id, layer)
    for name, layer in (("Background", "background"), ("Stream", "stream"), ("Paused", "paused")):
        feed_id = miniflux.conn.execute("SELECT id FROM public.feeds WHERE title = %s", (name,)).fetchone()[0]
        set_layer(miniflux, feed_id, layer)
    finish_setup(miniflux)
    sign_in(client)

    home = client.get("/niceflux/api/home").json()

    assert [(b["title"], [p["title"] for p in b["posts"]]) for b in home["faves"]] == [
        ("Pell's Almanac", ["Lighthouses", "Fog signals"])]
    assert home["faves"][0]["posts"][0]["id"] == newest
    assert [(b["title"], b["fave"], b["unread"]) for b in home["following"]] == [
        ("Tidepool Letters", False, True),   # blogs with unread posts first, by their newest unread (043)
        ("Sawdust", False, True),            # its newest post (4h) is read; it sorts by the unread one (4d)
        ("Old Fave", True, True),            # unread, but fetched before FAVES_DAYS: not in Faves
        ("Overgrown Index", False, False),   # then the rest by latest post
        ("Halfway Proof", True, False),      # a caught-up fave drops in here, marked ★
        ("Quiet Blog", False, False),        # nothing left in Miniflux's window: last
    ]
    titles = [b["title"] for b in home["following"]]
    assert {"Background", "Stream", "Paused", "Hidden"}.isdisjoint(titles)
    assert home["following"][-1]["latest"] is None
    assert home["following"][-1]["recent"] == []
    # An opened line lists the blog's newest posts, newest first (035).
    assert 1 <= len(home["following"][0]["recent"]) <= 3
    assert [p["published_at"] for p in home["following"][0]["recent"]] == sorted(
        (p["published_at"] for p in home["following"][0]["recent"]), reverse=True)
    assert home["following"][0]["recent"][0] == home["following"][0]["latest"]
    # The newest post is read: the line shows the newest unread one (043).
    assert home["following"][1]["latest"]["id"] == glue
    assert home["following"][1]["recent"][0]["title"] == "Finishing oils"
    assert home["needs_setup"] is False and home["synced_at"]


def test_faves_posts_carry_card_details(miniflux, make_app):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "Pell's Almanac")
    miniflux.conn.execute(
        "INSERT INTO public.entries (user_id, feed_id, hash, published_at, title, url, content) VALUES "
        "(%s, %s, 'c1', now() - interval '1 hour', 'Lighthouses', 'https://x/1', %s)",
        (me, feed, '<p>Keepers were <b>paid</b> less than cooks.</p><img src="http://plain/a.png">'
                   '<img src="https://secure/b.png">'))
    client = make_app(FakeMiniflux(me))
    set_layer(miniflux, feed, "faves")
    finish_setup(miniflux)
    sign_in(client)

    post = client.get("/niceflux/api/home").json()["faves"][0]["posts"][0]
    assert post["feed_title"] == "Pell's Almanac"
    assert post["preview"] == "Keepers were paid less than cooks."
    assert post["image"] == "https://secure/b.png"  # only https images: Nextflux is served over HTTPS


def test_post_details_for_the_reader_controls(miniflux, make_app):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "Halfway Proof")
    entry = miniflux.entry(me, feed)
    client = make_app(FakeMiniflux(me))
    set_layer(miniflux, feed, "faves")
    sign_in(client)

    assert client.get(f"/niceflux/api/posts/{entry}").json() == {
        "id": entry, "feed_id": feed, "feed_title": "Halfway Proof", "layer": "faves", "rating": None}
    assert client.get("/niceflux/api/posts/99999").status_code == 404


def test_layer_changes_pause_and_resume_in_miniflux(miniflux, make_app):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "A")
    fake = FakeMiniflux(me)
    client = make_app(fake)
    sign_in(client)

    assert client.put(f"/niceflux/api/feeds/{feed}/layer", json={"layer": "faves"}).json()["previous"] == "following"
    client.put(f"/niceflux/api/feeds/{feed}/layer", json={"layer": "paused"})
    client.put(f"/niceflux/api/feeds/{feed}/layer", json={"layer": "faves"})

    assert fake.writes() == [("PUT", f"/v1/feeds/{feed}", {"disabled": True}),
                             ("PUT", f"/v1/feeds/{feed}", {"disabled": False})]
    row = miniflux.conn.execute(
        "SELECT layer, layer_source FROM niceflux.feeds WHERE miniflux_feed_id = %s", (feed,)).fetchone()
    assert row == ("faves", "manual")
    assert client.put(f"/niceflux/api/feeds/{feed}/layer", json={"layer": "front"}).status_code == 422
    assert client.put("/niceflux/api/feeds/999/layer", json={"layer": "faves"}).status_code == 404


def test_manual_sync_asks_miniflux_at_most_once_a_minute(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    client = make_app(fake)
    sign_in(client)

    assert client.post("/niceflux/api/sync").json()["refreshed"] is True
    assert client.post("/niceflux/api/sync").json()["refreshed"] is False
    assert [c for c in fake.writes() if c[1] == "/v1/feeds/refresh"] == [("PUT", "/v1/feeds/refresh", None)]


def test_curate_lists_every_feed_with_layer_and_hidden_flag(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    a = miniflux.feed(me, cat, "A")
    h = miniflux.feed(me, cat, "H", hidden=True)
    miniflux.entry(me, a)
    client = make_app(FakeMiniflux(me))
    sign_in(client)

    feeds = {f["feed_id"]: f for f in client.get("/niceflux/api/curate").json()["feeds"]}
    assert feeds[a]["layer"] == "following" and feeds[a]["last_post_at"]
    assert feeds[h]["hidden"] is True and feeds[h]["last_post_at"] is None
