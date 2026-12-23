"""The web server wakes once a second between requests, not ten times (see niceflux/__main__.py)."""

from __future__ import annotations

import asyncio

import uvicorn

from niceflux.__main__ import _server_class


async def _app(scope, receive, send):
    pass


async def test_server_wakes_once_a_second_and_keeps_the_date_header(monkeypatch):
    config = uvicorn.Config(_app, lifespan="off")
    config.load()
    server = _server_class()(config)
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            server.should_exit = True

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    await server.main_loop()

    assert sleeps == [1, 1, 1]
    # uvicorn's on_tick still refreshes the Date header: a uvicorn upgrade that changes it fails here.
    assert any(name == b"date" for name, _ in server.server_state.default_headers)
