"""Post content for the reader (design.md §4.4, decisions 005 and 013).

Content comes from Miniflux's API, which routes `http` images through its media proxy. Miniflux
already sanitizes it; niceflux cleans it again with an allowlist, and the browser shows it in a
sandboxed iframe with scripts off.
"""

from __future__ import annotations

import re

import nh3

SUMMARY_ONLY_CHARS = 300  # less visible text than this looks like a summary, not the whole post

_TAGS = nh3.ALLOWED_TAGS | {"figure", "figcaption", "picture", "source", "video", "audio", "mark", "time"}
_ATTRIBUTES = {
    **nh3.ALLOWED_ATTRIBUTES,
    "img": {"src", "alt", "title", "width", "height", "srcset", "sizes", "loading"},
    "source": {"src", "srcset", "type", "media", "sizes"},
    "video": {"src", "poster", "controls", "width", "height"},
    "audio": {"src", "controls"},
    "a": {"href", "title"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
}


def clean(html: str) -> str:
    return nh3.clean(
        html or "",
        tags=_TAGS,
        attributes=_ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
    )


def visible_text_length(html: str) -> int:
    text = re.sub(r"<[^>]+>", " ", html)
    return len(" ".join(text.split()))


def reader_post(entry: dict, nextflux_url: str | None) -> dict:
    content = clean(entry.get("content", ""))
    feed = entry.get("feed") or {}
    post = {
        "id": entry["id"],
        "feed_id": entry["feed_id"],
        "feed_title": feed.get("title", ""),
        "title": entry.get("title", ""),
        "url": entry.get("url", ""),
        "author": entry.get("author", ""),
        "published_at": entry.get("published_at"),
        "reading_time": entry.get("reading_time", 0),
        "read": entry.get("status") == "read",
        "content": content,
        "summary_only": visible_text_length(content) < SUMMARY_ONLY_CHARS,
        "nextflux_url": None,
    }
    if nextflux_url:
        post["nextflux_url"] = f"{nextflux_url}/feed/{entry['feed_id']}/article/{entry['id']}"
    return post
