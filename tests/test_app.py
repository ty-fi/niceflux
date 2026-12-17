"""The app end to end: startup, the background sync and /healthz."""

from conftest import FakeMiniflux, wait_for


def test_healthz_after_first_sync(miniflux, make_app):
    me = miniflux.user()
    miniflux.feed(me, miniflux.category(me), "Pell's Almanac")
    client = make_app(FakeMiniflux(me))

    body = client.get("/healthz").json()
    assert body["status"] == "ok"
    assert body["database"] is True
    assert body["miniflux"]["ok"] is True
    assert body["schema"] == {"version": 137, "supported": True, "error": None}
    assert body["last_sync"]


def test_app_shell_and_files_are_public(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()))
    assert "niceflux" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/sw.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/manifest.webmanifest").json()["display"] == "standalone"
    assert client.get("/static/icons/icon-512.png").status_code == 200


def test_healthz_reports_miniflux_down_without_failing(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    fake.down = True
    client = make_app(fake)

    response = client.get("/healthz")
    body = response.json()
    assert response.status_code == 200  # the container stays healthy; the problem is reported
    assert body["status"] == "degraded"
    assert body["miniflux"]["ok"] is False
    assert body["last_sync"] is None


def test_healthz_reports_a_changed_schema(miniflux, make_app):
    me = miniflux.user()
    miniflux.conn.execute("ALTER TABLE public.categories DROP COLUMN hide_globally")
    client = make_app(FakeMiniflux(me))

    body = wait_for(client, lambda b: b["schema"]["error"])
    assert body["status"] == "degraded"
    assert "Miniflux schema changed" in body["schema"]["error"]
