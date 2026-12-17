"""The app end to end: startup, /healthz, and the pass-through proxy to Nextflux (decisions 021, 028)."""

import httpx

from conftest import FakeMiniflux, wait_for

PAGE = "<!doctype html><html><head><title>Nextflux</title></head><body><div id=root></div></body></html>"


def fake_nextflux(calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url), request.headers.get("accept-encoding"), request.content))
        path = request.url.path
        if path.endswith(".js"):
            return httpx.Response(200, content=b"console.log(1)", headers={
                "content-type": "text/javascript", "etag": '"abc"', "cache-control": "max-age=31536000"})
        if path == "/missing.png":
            return httpx.Response(404, text="nope")
        # Like Nextflux's Caddy: the app's page for every route.
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html; charset=utf-8", "etag": '"page"'})
    return httpx.MockTransport(handler)


def test_healthz_after_first_sync(miniflux, make_app):
    me = miniflux.user()
    miniflux.feed(me, miniflux.category(me), "Pell's Almanac")
    client = make_app(FakeMiniflux(me), http_transport=fake_nextflux([]), nextflux_upstream="http://nextflux:3000")

    body = client.get("/healthz").json()
    assert body["status"] == "ok"
    assert body["database"] is True and body["miniflux"]["ok"] is True
    assert body["nextflux"] == {"ok": True, "upstream": "http://nextflux:3000"}
    assert body["schema"] == {"version": 137, "supported": True, "error": None}
    assert body["last_sync"]


def test_nextflux_pages_get_the_overlay_and_everything_else_passes_through(miniflux, make_app):
    calls = []
    client = make_app(FakeMiniflux(miniflux.user()), http_transport=fake_nextflux(calls),
                      nextflux_upstream="http://nextflux:3000")

    page = client.get("/feed/3/article/7?x=1")  # any app route serves the page
    assert page.status_code == 200
    assert page.text.count('<script type="module" src="/niceflux/overlay.js"></script>') == 1
    assert page.text.index("/niceflux/overlay.js") < page.text.index("</head>")
    assert "etag" not in page.headers and page.headers["cache-control"] == "no-cache"
    assert calls[-1][:3] == ("GET", "http://nextflux:3000/feed/3/article/7?x=1", "identity")

    script = client.get("/assets/index-abc.js")
    assert script.text == "console.log(1)" and "niceflux" not in script.text
    assert script.headers["etag"] == '"abc"' and script.headers["cache-control"] == "max-age=31536000"
    assert client.get("/missing.png").status_code == 404

    client.post("/some/form", content=b"a=1")
    assert calls[-1][0] == "POST" and calls[-1][3] == b"a=1"


def test_overlay_off_is_a_pure_pass_through(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()), http_transport=fake_nextflux([]),
                      nextflux_upstream="http://nextflux:3000", overlay=False)
    assert client.get("/").text == PAGE
    assert client.get("/niceflux/config").json()["overlay"] is False


def test_overlay_files_and_config_are_public(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()), http_transport=fake_nextflux([]),
                      nextflux_upstream="http://nextflux:3000")
    js = client.get("/niceflux/overlay.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript")
    assert client.get("/niceflux/overlay.css").headers["content-type"].startswith("text/css")
    assert client.get("/niceflux/config").json()["overlay"] is True
    assert client.get("/niceflux/nothing-here").status_code == 404  # never passed to Nextflux


def test_without_nextflux(miniflux, make_app):
    me = miniflux.user()
    unset = make_app(FakeMiniflux(me))
    assert unset.get("/").status_code == 503

    def refuse(request):
        raise httpx.ConnectError("refused")

    down = make_app(FakeMiniflux(me), http_transport=httpx.MockTransport(refuse),
                    nextflux_upstream="http://nextflux:3000")
    assert down.get("/").status_code == 502
    body = down.get("/healthz").json()
    assert body["nextflux"]["ok"] is False and body["status"] == "degraded"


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
