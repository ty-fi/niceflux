"""Shared fixtures. Integration tests need a scratch Postgres in TEST_DATABASE_URL (CI provides one).

Each test gets a fresh copy of the Miniflux tables niceflux reads (tests/miniflux_schema.sql) and an
empty `niceflux` schema. Tests that write to the database are skipped when TEST_DATABASE_URL is unset.
"""

from __future__ import annotations

import base64
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from niceflux import db
from niceflux.config import Settings
from niceflux.main import create_app

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
SCHEMA_SQL = (Path(__file__).parent / "miniflux_schema.sql").read_text()
needs_db = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")


def ago(**kwargs) -> datetime:
    return datetime.now(timezone.utc) - timedelta(**kwargs)


class Miniflux:
    """Writes rows into the stand-in Miniflux tables, the way Miniflux itself would."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self._n = 0

    def user(self, username: str = "me") -> int:
        return self.conn.execute(
            "INSERT INTO public.users (username) VALUES (%s) RETURNING id", (username,)).fetchone()[0]

    def category(self, user_id: int, title: str = "Blogs", hidden: bool = False) -> int:
        return self.conn.execute(
            "INSERT INTO public.categories (user_id, title, hide_globally) VALUES (%s, %s, %s) RETURNING id",
            (user_id, title, hidden)).fetchone()[0]

    def feed(self, user_id: int, category_id: int, title: str, *, url: str | None = None,
             disabled: bool = False, hidden: bool = False) -> int:
        url = url or f"https://{title.lower().replace(' ', '-')}.example/feed.xml"
        return self.conn.execute(
            "INSERT INTO public.feeds (user_id, category_id, title, feed_url, site_url, disabled, hide_globally) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (user_id, category_id, title, url, url.rsplit("/", 1)[0], disabled, hidden)).fetchone()[0]

    def entry(self, user_id: int, feed_id: int, *, title: str | None = None, published: datetime | None = None,
              status: str = "unread", reading_time: int = 3, changed: datetime | None = None,
              created: datetime | None = None) -> int:
        """A post. `changed` is when its status last changed: posts read in one bulk action share it."""
        self._n += 1
        published = published or ago(hours=self._n)
        changed = changed or published + timedelta(seconds=self._n)  # one-at-a-time by default
        return self.conn.execute(
            "INSERT INTO public.entries (user_id, feed_id, hash, published_at, created_at, changed_at, title, url, "
            "status, reading_time) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (user_id, feed_id, f"h{self._n}", published, created or published, changed, title or f"Post {self._n}",
             f"https://example.com/p/{self._n}", status, reading_time)).fetchone()[0]

    def set_feed(self, feed_id: int, **columns) -> None:
        sets = ", ".join(f"{name} = %s" for name in columns)
        self.conn.execute(f"UPDATE public.feeds SET {sets} WHERE id = %s", (*columns.values(), feed_id))

    def delete_feed(self, feed_id: int) -> None:
        self.conn.execute("DELETE FROM public.feeds WHERE id = %s", (feed_id,))


@pytest.fixture
def miniflux():
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute(SCHEMA_SQL)
        yield Miniflux(conn)


@pytest.fixture
async def pool(miniflux):
    pool = await db.open_pool(DATABASE_URL)
    await db.migrate(pool)
    yield pool
    await pool.close()


class FakeMiniflux:
    """A fake Miniflux API for app tests. Records every call; knows one user's password."""

    def __init__(self, user_id: int, username: str = "me", password: str = "right"):
        self.user_id, self.username, self.password = user_id, username, password
        self.calls: list[tuple[str, str, object]] = []
        self.other_users: dict[str, tuple[str, int]] = {}  # username -> (password, id)
        self.entries: dict[int, dict] = {}
        self.icons: dict[int, dict] = {}  # feed id -> Miniflux's icon JSON
        self.down = False
        self.timezone = "UTC"
        self.tokens: dict[str, int] = {}  # extra API tokens -> user id (sign-in with a token, 026)

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body))
        if self.down:
            return httpx.Response(503)
        path = request.url.path
        if path == "/v1/me":
            auth = request.headers.get("authorization")
            token = request.headers.get("x-auth-token")
            if token and token != "key":
                if token in self.tokens:
                    return httpx.Response(200, json={"id": self.tokens[token], "username": "x"})
                return httpx.Response(401, json={"error_message": "Access Unauthorized"})
            if auth is None:
                return httpx.Response(200, json={"id": self.user_id, "username": self.username, "timezone": self.timezone})
            username, _, password = base64.b64decode(auth.split()[1]).decode().partition(":")
            if username == self.username and password == self.password:
                return httpx.Response(200, json={"id": self.user_id, "username": username})
            if self.other_users.get(username, (None,))[0] == password:
                return httpx.Response(200, json={"id": self.other_users[username][1], "username": username})
            return httpx.Response(401, json={"error_message": "Access Unauthorized"})
        if path.startswith("/v1/feeds/") and path.endswith("/icon"):
            icon = self.icons.get(int(path.split("/")[3]))
            return httpx.Response(200, json=icon) if icon else httpx.Response(404, json={"error_message": "not found"})
        if path.startswith("/v1/entries/") and request.method == "GET":
            entry = self.entries.get(int(path.rsplit("/", 1)[1]))
            return httpx.Response(200, json=entry) if entry else httpx.Response(404)
        return httpx.Response(204)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)

    def writes(self) -> list[tuple[str, str, object]]:
        return [c for c in self.calls if c[0] != "GET"]


def app_settings(**overrides) -> Settings:
    return Settings(database_url=DATABASE_URL, miniflux_url="http://miniflux:8080", miniflux_api_key="key",
                    **overrides)


def wait_for(client: TestClient, check, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        body = client.get("/healthz").json()
        if check(body) or time.monotonic() > deadline:
            return body
        time.sleep(0.05)


@pytest.fixture
def make_app(miniflux):
    """make_app(fake, **settings) -> a started TestClient on https (the session cookie is Secure)."""
    clients = []

    def make(fake: FakeMiniflux, http_transport=None, **overrides) -> TestClient:
        client = TestClient(create_app(app_settings(**overrides), miniflux_transport=fake.transport,
                                       http_transport=http_transport),
                            base_url="https://testserver")
        client.__enter__()
        clients.append(client)
        wait_for(client, lambda b: b["last_sync"] or b["miniflux"]["error"])
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


def sign_in(client: TestClient, username: str = "me", password: str = "right"):
    return client.post("/niceflux/login", json={"username": username, "password": password})
