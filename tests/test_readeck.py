"""The Readeck view: unread bookmarks from Readeck, read-only (decision 038)."""

import httpx

from conftest import FakeMiniflux, sign_in

BOOKMARKS = [
    {"id": "abc", "title": "The quiet revolution in public libraries", "site_name": "The Atlantic",
     "site": "theatlantic.com", "url": "https://theatlantic.com/x", "reading_time": 14, "read_progress": 0,
     "created": "2026-12-18T10:00:00Z", "is_archived": False,
     "resources": {"icon": {"src": "http://readeck:8000/bm/ab/abc/img/icon.png"},
                   "thumbnail": {"src": "http://readeck:8000/bm/ab/abc/img/thumb.webp", "width": 380, "height": 200}}},
    {"id": "def", "title": "", "site_name": "", "site": "example.com", "url": "https://example.com/",
     "reading_time": None, "read_progress": 40, "created": "2026-12-11T10:00:00Z", "is_archived": False,
     "resources": {}},
]


def readeck(requests):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "readeck":
            requests.append(request)
            return httpx.Response(200, json=BOOKMARKS, headers={"Total-Count": "2"})
        return httpx.Response(200, text="<html></html>")
    return httpx.MockTransport(handler)


def test_readeck_lists_unread_bookmarks_with_public_links(miniflux, make_app):
    requests = []
    client = make_app(FakeMiniflux(miniflux.user()), http_transport=readeck(requests),
                      readeck_url="https://readeck.example.com", readeck_token="tok",
                      readeck_internal_url="http://readeck:8000")
    assert client.get("/niceflux/config").json()["readeck"] is True
    sign_in(client)

    body = client.get("/niceflux/api/readeck").json()
    req = requests[-1]
    assert req.headers["authorization"] == "Bearer tok"
    assert req.url.path == "/api/bookmarks"
    assert req.url.params.get_list("read_status") == ["unread", "reading"]
    assert req.url.params["is_archived"] == "false" and req.url.params["sort"] == "-created"
    first, second = body["bookmarks"]
    assert first["link"] == "https://readeck.example.com/bookmarks/abc"
    assert first["icon"] == "https://readeck.example.com/bm/ab/abc/img/icon.png"
    assert first["thumbnail"] == "https://readeck.example.com/bm/ab/abc/img/thumb.webp"
    assert (first["site"], first["reading_time"]) == ("The Atlantic", 14)
    assert (second["title"], second["site"], second["read_progress"]) == ("https://example.com/", "example.com", 40)
    assert second["icon"] is None and second["thumbnail"] is None
    # Read-only: niceflux never writes to Readeck.
    assert all(r.method == "GET" for r in requests)


def test_readeck_is_off_without_a_token(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()))
    assert client.get("/niceflux/config").json()["readeck"] is False
    sign_in(client)
    assert client.get("/niceflux/api/readeck").status_code == 404
