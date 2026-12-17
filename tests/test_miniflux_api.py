"""The Miniflux API client, against a fake Miniflux (no network, no database)."""

import json

import httpx

from niceflux.miniflux_api import MinifluxClient


def fake_miniflux(calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, request.url.path, body, request.headers.get("authorization"),
                      request.headers.get("x-auth-token")))
        if request.url.path == "/v1/me":
            if request.headers.get("authorization") == "Basic bWU6cmlnaHQ=":  # me:right
                return httpx.Response(200, json={"id": 1, "username": "me"})
            if request.headers.get("authorization"):
                return httpx.Response(401, json={"error_message": "Access Unauthorized"})
            return httpx.Response(200, json={"id": 1, "username": "me", "timezone": "America/Denver"})
        if request.url.path == "/v1/entries/7":
            return httpx.Response(200, json={"id": 7, "content": "<p>hi</p>"})
        return httpx.Response(204)

    return httpx.MockTransport(handler)


async def test_calls_and_payloads():
    calls = []
    client = MinifluxClient("http://miniflux:8080/", "key", transport=fake_miniflux(calls))
    try:
        assert (await client.me())["timezone"] == "America/Denver"
        assert (await client.entry(7))["content"] == "<p>hi</p>"
        await client.mark_read([3, 4])
        await client.mark_read([])  # no call
        await client.refresh_all_feeds()
        await client.set_feed_disabled(9, True)
        await client.delete_feed(9)
    finally:
        await client.aclose()

    assert [(m, p, b) for m, p, b, _, _ in calls] == [
        ("GET", "/v1/me", None),
        ("GET", "/v1/entries/7", None),
        ("PUT", "/v1/entries", {"entry_ids": [3, 4], "status": "read"}),
        ("PUT", "/v1/feeds/refresh", None),
        ("PUT", "/v1/feeds/9", {"disabled": True}),
        ("DELETE", "/v1/feeds/9", None),
    ]
    assert all(token == "key" for *_, token in calls)


async def test_check_login_uses_basic_auth_not_the_api_key():
    calls = []
    client = MinifluxClient("http://miniflux:8080", "key", transport=fake_miniflux(calls))
    try:
        assert (await client.check_login("me", "right"))["id"] == 1
        assert await client.check_login("me", "wrong") is None
    finally:
        await client.aclose()
    assert all(token is None for *_, token in calls)  # the API key never rides along
