"""Feed sync (design.md §5.3): new feeds, resubscribes, Paused mirroring and departures."""

from datetime import timedelta

from niceflux.sync import GONE_FEED_DAYS, sync_feeds

from conftest import ago


async def layers(pool) -> dict[int, str]:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT miniflux_feed_id, layer FROM niceflux.feeds")
        return {r["miniflux_feed_id"]: r["layer"] for r in await cur.fetchall()}


async def set_layer(pool, feed_id: int, layer: str) -> None:
    async with pool.connection() as conn:
        await conn.execute("UPDATE niceflux.feeds SET layer = %s WHERE miniflux_feed_id = %s", (layer, feed_id))


async def test_new_feeds_start_in_following(pool, miniflux):
    me = miniflux.user()
    cat = miniflux.category(me)
    a = miniflux.feed(me, cat, "Pell's Almanac")
    b = miniflux.feed(me, cat, "Halfway Proof")

    result = await sync_feeds(pool, me)

    assert result["added"] == 2
    assert await layers(pool) == {a: "following", b: "following"}
    assert (await sync_feeds(pool, me))["added"] == 0  # idempotent


async def test_only_this_users_feeds(pool, miniflux):
    me, other = miniflux.user("me"), miniflux.user("someone-else")
    mine = miniflux.feed(me, miniflux.category(me), "Mine")
    miniflux.feed(other, miniflux.category(other), "Theirs")

    await sync_feeds(pool, me)

    assert set(await layers(pool)) == {mine}


async def test_paused_mirrors_miniflux_disabled_and_resume_restores_layer(pool, miniflux):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "Tidepool Letters")
    await sync_feeds(pool, me)
    await set_layer(pool, feed, "faves")

    miniflux.set_feed(feed, disabled=True)  # paused in Miniflux or Nextflux
    assert (await sync_feeds(pool, me))["paused"] == 1
    assert (await layers(pool))[feed] == "paused"

    miniflux.set_feed(feed, disabled=False)  # resumed there
    assert (await sync_feeds(pool, me))["resumed"] == 1
    assert (await layers(pool))[feed] == "faves"


async def test_feed_disabled_when_first_seen_starts_paused(pool, miniflux):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "Long Division", disabled=True)

    await sync_feeds(pool, me)
    assert (await layers(pool))[feed] == "paused"

    miniflux.set_feed(feed, disabled=False)
    await sync_feeds(pool, me)
    assert (await layers(pool))[feed] == "following"


async def test_resubscribe_keeps_layer(pool, miniflux):
    me = miniflux.user()
    cat = miniflux.category(me)
    url = "https://overgrown.example/feed.xml"
    old = miniflux.feed(me, cat, "Overgrown Index", url=url)
    await sync_feeds(pool, me)
    await set_layer(pool, old, "faves")

    miniflux.delete_feed(old)
    assert (await sync_feeds(pool, me))["gone"] == 1

    new = miniflux.feed(me, cat, "Overgrown Index", url=url)  # same URL, new id
    result = await sync_feeds(pool, me)

    assert result["rematched"] == 1 and result["added"] == 0
    assert await layers(pool) == {new: "faves"}


async def test_gone_feeds_are_deleted_after_a_while(pool, miniflux):
    me = miniflux.user()
    feed = miniflux.feed(me, miniflux.category(me), "Clatter and Hum")
    await sync_feeds(pool, me)
    miniflux.delete_feed(feed)

    await sync_feeds(pool, me, now=ago(days=GONE_FEED_DAYS + 1))  # marked gone long ago
    assert feed in await layers(pool)

    result = await sync_feeds(pool, me)
    assert result["deleted"] == 1
    assert await layers(pool) == {}


async def test_feed_back_with_same_id_is_no_longer_gone(pool, miniflux):
    me = miniflux.user()
    cat = miniflux.category(me)
    feed = miniflux.feed(me, cat, "Lantern Slides")
    await sync_feeds(pool, me)
    async with pool.connection() as conn:
        await conn.execute("UPDATE niceflux.feeds SET gone_at = now() - interval '1 day'")

    await sync_feeds(pool, me)

    async with pool.connection() as conn:
        row = await (await conn.execute("SELECT gone_at FROM niceflux.feeds")).fetchone()
    assert row["gone_at"] is None
