"""First-run layer proposals (decision 020)."""

from niceflux.suggest import FeedHistory, proposed_layer

from conftest import FakeMiniflux, ago, sign_in


def history(**kwargs) -> FeedHistory:
    base = dict(disabled=False, total_posts=10, recent_posts=10, last_five=["unread"] * 5,
                single_reads=1, bulk_reads=0)
    return FeedHistory(**{**base, **kwargs})


def test_rules_in_order():
    assert proposed_layer(history(disabled=True, recent_posts=900))[0] == "paused"
    assert proposed_layer(history(recent_posts=200, last_five=["read"] * 5)) == ("stream", "About 7 posts a day")
    assert proposed_layer(history(last_five=["read", "read", "read", "unread", "unread"])) == \
        ("faves", "You read its last 3 posts")
    assert proposed_layer(history(last_five=["unread", "read", "read", "read", "read"])) == \
        ("faves", "You read 4 of its last 5")
    assert proposed_layer(history(last_five=["read", "bulk", "read", "read", "read"]))[0] == "faves"  # 4 of 5
    assert proposed_layer(history(last_five=["read", "bulk", "bulk", "read", "unread"]))[0] == "following"
    assert proposed_layer(history(single_reads=0, bulk_reads=6)) == \
        ("background", "None of its 10 posts read (6 cleared in bulk)")
    assert proposed_layer(history(total_posts=2, single_reads=0, last_five=["unread"] * 2)) == \
        ("following", "Too few posts to judge")
    assert proposed_layer(history(total_posts=0, recent_posts=0, single_reads=0, last_five=[])) == \
        ("following", "No posts in the last 6 months")


def test_proposals_from_miniflux_history(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    noise = miniflux.category(me, "Noise", hidden=True)
    fave = miniflux.feed(me, cat, "Pell's Almanac")
    busy = miniflux.feed(me, cat, "Wire Desk")
    ignored = miniflux.feed(me, cat, "Long Division")
    paused = miniflux.feed(me, cat, "Paused one", disabled=True)
    miniflux.feed(me, noise, "Hidden one")

    for day in range(1, 6):  # read one at a time
        miniflux.entry(me, fave, published=ago(days=day), status="read")
    for n in range(200):  # ~6.7 posts a day over 30 days
        miniflux.entry(me, busy, published=ago(hours=3 * n + 1))
    cleared = ago(days=1)
    for day in range(2, 8):  # all cleared in one "mark all as read"
        miniflux.entry(me, ignored, published=ago(days=day), status="read", changed=cleared)

    client = make_app(FakeMiniflux(me))
    sign_in(client)
    assert client.get("/niceflux/api/home").json()["needs_setup"] is True

    data = client.get("/niceflux/api/setup").json()
    proposed = {f["feed_id"]: (f["proposed"], f["reason"]) for f in data["feeds"]}
    assert proposed == {
        fave: ("faves", "You read its last 5 posts"),
        busy: ("stream", "About 7 posts a day"),
        ignored: ("background", "None of its 6 posts read (6 cleared in bulk)"),
        paused: ("paused", "Paused in Miniflux"),
    }
    assert data["hidden"] == 1


def test_apply_moves_feeds_backfills_reads_and_finishes_setup(miniflux, make_app):
    me = miniflux.user()
    cat = miniflux.category(me)
    a, b = miniflux.feed(me, cat, "A"), miniflux.feed(me, cat, "B")
    miniflux.entry(me, a, status="read")
    bulk_at = ago(hours=1)
    for _ in range(3):
        miniflux.entry(me, b, status="read", changed=bulk_at)
    fake = FakeMiniflux(me)
    client = make_app(fake)
    sign_in(client)

    result = client.post("/niceflux/api/setup", json={"feeds": [
        {"feed_id": a, "layer": "faves"}, {"feed_id": b, "layer": "paused"}]}).json()

    assert result == {"moved": 2, "reads_logged": 4}
    rows = dict(miniflux.conn.execute(
        "SELECT miniflux_feed_id, layer || ':' || layer_source FROM niceflux.feeds").fetchall())
    assert rows == {a: "faves:setup", b: "paused:setup"}
    assert ("PUT", f"/v1/feeds/{b}", {"disabled": True}) in fake.writes()  # paused in Miniflux too
    log = dict(miniflux.conn.execute("SELECT feed_id, bool_and(bulk) FROM niceflux.miniflux_read_log GROUP BY 1"))
    assert log == {a: False, b: True}
    assert client.get("/niceflux/api/home").json()["needs_setup"] is False


def test_setup_rejects_unknown_layers(miniflux, make_app):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "A")
    client = make_app(FakeMiniflux(me))
    sign_in(client)
    assert client.post("/niceflux/api/setup", json={"feeds": [{"feed_id": feed, "layer": "front"}]}).status_code == 422
