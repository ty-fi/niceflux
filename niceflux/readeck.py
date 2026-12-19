"""Unread Readeck bookmarks for the Readeck view (decision 038). Read-only: niceflux never changes a
bookmark; Readeck's own read state decides what's listed."""

from __future__ import annotations

import httpx

PAGE = 100  # bookmarks listed at most; a read-later queue longer than this is already a lot


class ReadeckClient:
    def __init__(self, public_url: str, token: str, *, internal_url: str | None = None, transport=None):
        self.public_url = public_url.rstrip("/")
        self.internal_url = (internal_url or public_url).rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.internal_url, headers={"Authorization": f"Bearer {token}", "User-Agent": "niceflux"},
            timeout=httpx.Timeout(20, connect=5), transport=transport,
        )

    def _public(self, src: str | None) -> str | None:
        """Readeck builds resource links from the host it was asked on; point them at the public one."""
        if not src:
            return None
        if src.startswith(self.internal_url):
            return self.public_url + src[len(self.internal_url):]
        return src

    async def unread(self) -> list[dict]:
        resp = await self._client.get("/api/bookmarks", params=[
            ("is_archived", "false"), ("read_status", "unread"), ("read_status", "reading"),
            ("sort", "-created"), ("limit", str(PAGE)),
        ])
        resp.raise_for_status()
        rows = []
        for b in resp.json():
            res = b.get("resources") or {}
            rows.append({
                "id": b["id"],
                "title": b.get("title") or b.get("url") or "(untitled)",
                "site": b.get("site_name") or b.get("site") or "",
                "reading_time": b.get("reading_time") or None,
                "read_progress": b.get("read_progress") or 0,
                "saved_at": b.get("created"),
                "icon": self._public((res.get("icon") or {}).get("src")),
                "thumbnail": self._public((res.get("thumbnail") or {}).get("src")),
                "link": f"{self.public_url}/bookmarks/{b['id']}",
            })
        return rows

    async def aclose(self) -> None:
        await self._client.aclose()

