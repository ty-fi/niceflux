"""The app end to end: startup, the background sync and /healthz."""

import time

import httpx
from fastapi.testclient import TestClient

from niceflux.config import Settings
from niceflux.main import create_app

from conftest import DATABASE_URL


def settings() -> Settings:
    return Settings(database_url=DATABASE_URL, miniflux_url="http://miniflux:8080", miniflux_api_key="key")


def wait_for(client: TestClient, check, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        body = client.get("/healthz").json()
        if check(body) or time.monotonic() > deadline:
            return body
        time.sleep(0.05)


def test_healthz_after_first_sync(miniflux):
    me = miniflux.user()
    miniflux.feed(me, miniflux.category(me), "Pell's Almanac")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"id": me, "timezone": "UTC"}))

    with TestClient(create_app(settings(), miniflux_transport=transport)) as client:
        body = wait_for(client, lambda b: b["last_sync"])
        assert client.get("/").status_code == 200

    assert body["status"] == "ok"
    assert body["database"] is True
    assert body["miniflux"]["ok"] is True
    assert body["schema"] == {"version": 137, "supported": True, "error": None}


def test_healthz_reports_miniflux_down_without_failing(miniflux):
    transport = httpx.MockTransport(lambda req: httpx.Response(503))

    with TestClient(create_app(settings(), miniflux_transport=transport)) as client:
        body = wait_for(client, lambda b: b["miniflux"]["error"])
        status = client.get("/healthz").status_code

    assert status == 200  # the container stays healthy; the problem is reported
    assert body["status"] == "degraded"
    assert body["miniflux"]["ok"] is False
    assert body["last_sync"] is None


def test_healthz_reports_a_changed_schema(miniflux):
    me = miniflux.user()
    miniflux.conn.execute("ALTER TABLE public.categories DROP COLUMN hide_globally")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"id": me}))

    with TestClient(create_app(settings(), miniflux_transport=transport)) as client:
        body = wait_for(client, lambda b: b["schema"]["error"])

    assert body["status"] == "degraded"
    assert "Miniflux schema changed" in body["schema"]["error"]
