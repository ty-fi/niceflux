"""Dismissing, ratings, app events and the read poller (decisions 002, 007, 009, 010, 011)."""

from niceflux import db
from niceflux.reads import poll_reads
from niceflux.setup import READ_LOG_CHECKPOINT_KEY

from conftest import FakeMiniflux, ago, sign_in


def events(miniflux):
    return miniflux.conn.execute(
        "SELECT entry_id, kind, source, value FROM niceflux.events ORDER BY id").fetchall()


def test_dismiss_marks_read_in_one_call_and_logs_skips(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    client = make_app(fake)
    sign_in(client)

    response = client.post("/niceflux/api/dismiss", json={"posts": [{"id": 5, "feed_id": 1}, {"id": 6, "feed_id": 1}],
                                                 "source": "home"})

    assert response.status_code == 200
    assert fake.writes() == [("PUT", "/v1/entries", {"entry_ids": [5, 6], "status": "read"})]
    assert events(miniflux) == [(5, "dismiss", "home", None), (6, "dismiss", "home", None)]
    dismissed = miniflux.conn.execute(
        "SELECT entry_id FROM niceflux.post_state WHERE dismissed_at IS NOT NULL ORDER BY 1").fetchall()
    assert dismissed == [(5,), (6,)]


def test_rating_set_change_and_clear(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    feed = miniflux.feed(fake.user_id, miniflux.category(fake.user_id), "A")
    entry = miniflux.entry(fake.user_id, feed)
    client = make_app(fake)
    sign_in(client)

    rating = lambda: client.get(f"/niceflux/api/posts/{entry}").json()["rating"]  # noqa: E731
    client.put(f"/niceflux/api/posts/{entry}/rating", json={"rating": 1, "feed_id": feed})
    assert rating() == 1
    client.put(f"/niceflux/api/posts/{entry}/rating", json={"rating": -1, "feed_id": feed})
    assert rating() == -1
    client.put(f"/niceflux/api/posts/{entry}/rating", json={"rating": 0, "feed_id": feed})
    assert rating() is None
    assert [e[3] for e in events(miniflux) if e[1] == "rate"] == [1, -1, 0]
    assert client.put(f"/niceflux/api/posts/{entry}/rating", json={"rating": 5, "feed_id": feed}).status_code == 422


def test_app_events_and_post_state(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    client = make_app(fake)
    sign_in(client)

    body = {"events": [
        {"kind": "open", "entry_id": 3, "feed_id": 1, "source": "digest"},
        {"kind": "read_time", "entry_id": 3, "feed_id": 1, "source": "digest", "value": 12000},
        {"kind": "read_time", "entry_id": 3, "feed_id": 1, "value": 3000},
        {"kind": "dismiss", "entry_id": 3, "feed_id": 1},       # only the server logs dismisses
        {"kind": "open", "entry_id": 4, "feed_id": 1, "source": "nowhere"},
    ]}
    assert client.post("/niceflux/api/events", json=body).json() == {"stored": 4}

    assert events(miniflux) == [(3, "open", "digest", None), (3, "read_time", "digest", 12000),
                                (3, "read_time", None, 3000), (4, "open", None, None)]
    state = miniflux.conn.execute("SELECT read_ms, opened_at IS NOT NULL FROM niceflux.post_state WHERE entry_id = 3").fetchone()
    assert state == (15000, True)
    # Opened posts are marked read in Miniflux: Nextflux doesn't for posts niceflux opens (031).
    assert ("PUT", "/v1/entries", {"entry_ids": [3, 4], "status": "read"}) in fake.writes()


async def test_read_poller_logs_single_and_bulk_reads(pool, miniflux):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "A")
    old = miniflux.entry(me, feed, status="read", changed=ago(days=3))

    # First poll on a new install only sets the checkpoint.
    assert await poll_reads(pool, me) == {"logged": 0, "bulk": 0}
    assert await db.get_state(pool, READ_LOG_CHECKPOINT_KEY)

    single = miniflux.entry(me, feed, status="read", changed=ago(seconds=-1))
    cleared = ago(seconds=-2)
    bulk = [miniflux.entry(me, feed, status="read", changed=cleared) for _ in range(3)]
    miniflux.entry(me, feed)  # unread

    assert await poll_reads(pool, me) == {"logged": 4, "bulk": 3}
    assert await poll_reads(pool, me) == {"logged": 0, "bulk": 0}  # nothing new
    log = dict(miniflux.conn.execute("SELECT entry_id, bulk FROM niceflux.miniflux_read_log").fetchall())
    assert log == {single: False, **{b: True for b in bulk}}
    assert old not in log  # before the checkpoint; setup's backfill covers history
