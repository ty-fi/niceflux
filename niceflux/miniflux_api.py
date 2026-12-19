"""Miniflux REST API client. Every write to Miniflux goes through here (design.md §2)."""

from __future__ import annotations

import base64

import httpx

USER_AGENT = "niceflux"


class MinifluxClient:
    def __init__(self, base_url: str, api_key: str, *, timeout: float = 30.0, transport=None):
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={"X-Auth-Token": api_key, "User-Agent": USER_AGENT},
            timeout=timeout,
            transport=transport,
        )

    async def me(self) -> dict:
        """The API key's user: id, username, timezone (used for digest weeks, decision 018)."""
        resp = await self._client.get("/v1/me")
        resp.raise_for_status()
        return resp.json()

    async def check_login(self, username: str | None = None, password: str | None = None,
                          token: str | None = None) -> dict | None:
        """The user for these credentials (a username and password, or an API token), or None if
        Miniflux refuses them (decisions 015, 026)."""
        headers = {"User-Agent": USER_AGENT}
        auth = None
        if token:
            headers["X-Auth-Token"] = token
        else:
            auth = (username or "", password or "")
        async with httpx.AsyncClient(base_url=self._base_url, auth=auth, headers=headers,
                                     timeout=self._timeout, transport=self._transport) as client:
            resp = await client.get("/v1/me")
        if resp.status_code in (401, 403):
            return None
        resp.raise_for_status()
        return resp.json()

    async def entry(self, entry_id: int) -> dict:
        """One post, with its content rewritten for Miniflux's media proxy (decision 013)."""
        resp = await self._client.get(f"/v1/entries/{entry_id}")
        resp.raise_for_status()
        return resp.json()

    async def feed_icon(self, feed_id: int) -> tuple[str, bytes] | None:
        """The feed's favicon as (media type, bytes), or None if Miniflux has none (036)."""
        resp = await self._client.get(f"/v1/feeds/{feed_id}/icon")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        body = resp.json()
        data = body.get("data") or ""           # "image/png;base64,iVBOR..."
        mime, _, encoded = data.partition(";base64,")
        if not encoded:
            return None
        return (body.get("mime_type") or mime or "image/x-icon"), base64.b64decode(encoded)

    async def mark_read(self, entry_ids: list[int]) -> None:
        if not entry_ids:
            return
        resp = await self._client.put("/v1/entries", json={"entry_ids": list(entry_ids), "status": "read"})
        resp.raise_for_status()

    async def refresh_all_feeds(self) -> None:
        """Ask Miniflux to fetch every feed now. It runs in the background (decision 019)."""
        resp = await self._client.put("/v1/feeds/refresh")
        resp.raise_for_status()

    async def set_feed_disabled(self, feed_id: int, disabled: bool) -> None:
        """Pause or resume a feed (decision 004)."""
        resp = await self._client.put(f"/v1/feeds/{feed_id}", json={"disabled": disabled})
        resp.raise_for_status()

    async def delete_feed(self, feed_id: int) -> None:
        """Unsubscribe. Miniflux also deletes the feed's posts."""
        resp = await self._client.delete(f"/v1/feeds/{feed_id}")
        resp.raise_for_status()

    async def aclose(self) -> None:
        await self._client.aclose()
