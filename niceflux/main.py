"""The web app: startup, background jobs and HTTP routes."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import resources

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, auth, db, miniflux_db, setup
from .config import Settings
from .content import reader_post
from .db import LAYERS
from .home import build_home
from .layers import UnknownFeed, feed_layers, set_layer
from .miniflux_api import MinifluxClient
from .sync import FEED_SYNC_MINUTES, sync_feeds

log = logging.getLogger("niceflux")

RETRY_SECONDS = 60          # after a failed sync (Miniflux down, say), try again sooner than usual
REFRESH_MIN_SECONDS = 60    # a manual sync asks Miniflux to fetch at most once a minute (019)
STATIC = resources.files("niceflux").joinpath("static")


@dataclass
class Runtime:
    """What the app has learned about Miniflux, shown on /healthz."""

    user_id: int | None = None
    timezone: str | None = None
    schema_version: int | None = None
    schema_supported: bool | None = None
    schema_error: str | None = None
    miniflux_ok: bool = False
    miniflux_error: str | None = None
    last_sync: datetime | None = None
    last_sync_result: dict | None = None
    last_refresh: float | None = None  # time.monotonic() of the last "refresh all feeds"


async def check_schema(pool, runtime: Runtime) -> None:
    """Schema guard (design.md §5.1): warn when Miniflux's schema is outside the tested range."""
    try:
        version = await miniflux_db.schema_version(pool)
    except miniflux_db.SchemaChanged as exc:
        runtime.schema_error = str(exc)
        return
    runtime.schema_version = version
    supported = version in miniflux_db.SUPPORTED_SCHEMA_VERSIONS
    if not supported and runtime.schema_supported is not False:
        log.warning("Miniflux schema version %s is outside the tested range %s-%s; carrying on",
                    version, miniflux_db.SUPPORTED_SCHEMA_VERSIONS.start,
                    miniflux_db.SUPPORTED_SCHEMA_VERSIONS.stop - 1)
    runtime.schema_supported = supported


async def run_sync(pool, client: MinifluxClient, runtime: Runtime) -> dict:
    """One full sync pass: who the user is, the schema guard, then feed sync."""
    try:
        me = await client.me()
    except Exception as exc:
        runtime.miniflux_ok = False
        runtime.miniflux_error = f"{type(exc).__name__}: {exc}"
        raise
    runtime.miniflux_ok, runtime.miniflux_error = True, None
    runtime.user_id, runtime.timezone = me["id"], me.get("timezone")

    await check_schema(pool, runtime)
    try:
        result = await sync_feeds(pool, runtime.user_id)
    except miniflux_db.SchemaChanged as exc:
        runtime.schema_error = str(exc)
        raise
    runtime.schema_error = None
    runtime.last_sync = datetime.now(timezone.utc)
    runtime.last_sync_result = result
    return result


async def sync_forever(pool, client: MinifluxClient, runtime: Runtime, lock: asyncio.Lock) -> None:
    while True:
        delay = FEED_SYNC_MINUTES * 60
        try:
            async with lock:
                result = await run_sync(pool, client, runtime)
            if any(result.values()):
                log.info("feed sync: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("feed sync failed: %s: %s", type(exc).__name__, exc)
            delay = RETRY_SECONDS
        await asyncio.sleep(delay)


class Login(BaseModel):
    username: str
    password: str


class LayerChange(BaseModel):
    layer: str


class SetupAssignment(BaseModel):
    feed_id: int
    layer: str


class SetupApply(BaseModel):
    feeds: list[SetupAssignment]


class EntryIds(BaseModel):
    entry_ids: list[int]


def create_app(settings: Settings | None = None, *, miniflux_transport=None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = await db.open_pool(settings.database_url)
        await db.migrate(app.state.pool)
        app.state.miniflux = MinifluxClient(settings.miniflux_url, settings.miniflux_api_key,
                                            transport=miniflux_transport)
        app.state.runtime = Runtime()
        app.state.sync_lock = asyncio.Lock()
        app.state.login_limiter = auth.LoginLimiter()
        syncer = asyncio.create_task(
            sync_forever(app.state.pool, app.state.miniflux, app.state.runtime, app.state.sync_lock))
        try:
            yield
        finally:
            syncer.cancel()
            await asyncio.gather(syncer, return_exceptions=True)
            await app.state.miniflux.aclose()
            await app.state.pool.close()

    app = FastAPI(title="niceflux", version=__version__, lifespan=lifespan)
    app_html = STATIC.joinpath("app.html").read_text()

    # ---- public: the app shell, its files, sign-in and health ----

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index():
        return HTMLResponse(app_html, headers={"Cache-Control": "no-cache"})

    @app.get("/sw.js", include_in_schema=False)
    async def service_worker():
        # Served from the root so its scope covers the whole app (design.md §5.5).
        return FileResponse(str(STATIC.joinpath("sw.js")), media_type="text/javascript",
                            headers={"Cache-Control": "no-cache"})

    @app.get("/manifest.webmanifest", include_in_schema=False)
    async def manifest():
        return FileResponse(str(STATIC.joinpath("manifest.webmanifest")),
                            media_type="application/manifest+json")

    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

    @app.post("/login")
    async def login(body: Login, request: Request, response: Response):
        limiter: auth.LoginLimiter = request.app.state.login_limiter
        client_key = request.client.host if request.client else "unknown"
        if limiter.blocked(client_key):
            raise HTTPException(429, "Too many failed sign-ins. Wait a minute and try again.")
        miniflux: MinifluxClient = request.app.state.miniflux
        try:
            user = await miniflux.check_login(body.username, body.password)
            owner_id = request.app.state.runtime.user_id or (await miniflux.me())["id"]
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't reach Miniflux: {type(exc).__name__}")
        if user is None:
            limiter.failed(client_key)
            raise HTTPException(401, "Miniflux didn't accept that username and password.")
        if user["id"] != owner_id:
            limiter.failed(client_key)
            raise HTTPException(403, "This niceflux belongs to a different Miniflux user.")
        token = await auth.create_session(request.app.state.pool)
        response.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_DAYS * 86400, path="/",
                            httponly=True, secure=True, samesite="lax")
        return {"ok": True}

    @app.post("/logout")
    async def logout(request: Request, response: Response):
        await auth.end_session(request.app.state.pool, request.cookies.get(auth.COOKIE))
        response.delete_cookie(auth.COOKIE, path="/")
        return {"ok": True}

    @app.get("/healthz")
    async def healthz(request: Request):
        runtime: Runtime = request.app.state.runtime
        try:
            async with request.app.state.pool.connection() as conn:
                await conn.execute("SELECT 1")
            database_ok = True
        except Exception:
            database_ok = False
        body = {
            "status": "ok" if database_ok and runtime.miniflux_ok and not runtime.schema_error else "degraded",
            "version": __version__,
            "database": database_ok,
            "miniflux": {"ok": runtime.miniflux_ok, "error": runtime.miniflux_error},
            "schema": {
                "version": runtime.schema_version,
                "supported": runtime.schema_supported,
                "error": "Miniflux schema changed: " + runtime.schema_error if runtime.schema_error else None,
            },
            "last_sync": runtime.last_sync.isoformat() if runtime.last_sync else None,
        }
        # Only a dead database fails the container healthcheck; Miniflux trouble is reported, not fatal.
        return JSONResponse(body, status_code=200 if database_ok else 503)

    # ---- the app's API: needs a session ----

    api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_session)])

    def user_id(request: Request) -> int:
        runtime: Runtime = request.app.state.runtime
        if runtime.schema_error:
            raise HTTPException(503, "Miniflux schema changed: " + runtime.schema_error)
        if runtime.user_id is None:
            raise HTTPException(503, "niceflux hasn't reached Miniflux yet. Check /healthz.")
        return runtime.user_id

    async def ensure_synced(request: Request) -> int:
        """The user id, after at least one feed sync (so a fresh install has its feeds)."""
        runtime: Runtime = request.app.state.runtime
        if runtime.last_sync is None:
            async with request.app.state.sync_lock:
                if runtime.last_sync is None:
                    try:
                        await run_sync(request.app.state.pool, request.app.state.miniflux, runtime)
                    except Exception:
                        pass
        return user_id(request)

    @api.get("/session")
    async def session(request: Request):
        return {"ok": True}

    @api.get("/home")
    async def home(request: Request):
        uid = await ensure_synced(request)
        pool = request.app.state.pool
        runtime: Runtime = request.app.state.runtime
        body = await build_home(pool, settings, uid)
        body["needs_setup"] = await setup.needs_setup(pool)
        body["synced_at"] = runtime.last_sync.isoformat() if runtime.last_sync else None
        body["nextflux"] = bool(settings.nextflux_url)
        body["linkflux"] = bool(settings.linkflux_url)
        return body

    @api.get("/setup")
    async def get_setup(request: Request):
        uid = await ensure_synced(request)
        return await setup.proposals(request.app.state.pool, uid)

    @api.post("/setup")
    async def post_setup(body: SetupApply, request: Request):
        uid = await ensure_synced(request)
        for item in body.feeds:
            if item.layer not in LAYERS:
                raise HTTPException(422, f"unknown layer {item.layer!r}")
        return await setup.apply(request.app.state.pool, request.app.state.miniflux, uid,
                                 {item.feed_id: item.layer for item in body.feeds})

    @api.get("/posts/{entry_id}/content")
    async def post_content(entry_id: int, request: Request):
        try:
            entry = await request.app.state.miniflux.entry(entry_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(404, "Miniflux doesn't have that post anymore.")
            raise HTTPException(502, f"Miniflux answered {exc.response.status_code}")
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't reach Miniflux: {type(exc).__name__}")
        return reader_post(entry, settings.nextflux_url)

    @api.post("/posts/read")
    async def posts_read(body: EntryIds, request: Request):
        """Mark posts read in Miniflux: sent after BOUNCE_MS in the reader, or on Open original (006).
        The app sends one post per call, so Miniflux records them as one-at-a-time reads (007)."""
        try:
            await request.app.state.miniflux.mark_read(body.entry_ids)
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't mark read in Miniflux: {type(exc).__name__}")
        return {"ok": True}

    @api.put("/feeds/{feed_id}/layer")
    async def put_layer(feed_id: int, body: LayerChange, request: Request):
        if body.layer not in LAYERS:
            raise HTTPException(422, f"unknown layer {body.layer!r}")
        try:
            previous = await set_layer(request.app.state.pool, request.app.state.miniflux, feed_id, body.layer)
        except UnknownFeed:
            raise HTTPException(404, "no such feed")
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't update the feed in Miniflux: {type(exc).__name__}")
        return {"feed_id": feed_id, "layer": body.layer, "previous": previous}

    @api.post("/sync")
    async def manual_sync(request: Request):
        """The ↻ on Home (decision 019): ask Miniflux to fetch every feed, then sync niceflux."""
        runtime: Runtime = request.app.state.runtime
        refreshed = False
        if runtime.last_refresh is None or time.monotonic() - runtime.last_refresh > REFRESH_MIN_SECONDS:
            try:
                await request.app.state.miniflux.refresh_all_feeds()
                runtime.last_refresh, refreshed = time.monotonic(), True
            except httpx.HTTPError as exc:
                log.warning("refresh all feeds failed: %s", exc)
        async with request.app.state.sync_lock:
            try:
                await run_sync(request.app.state.pool, request.app.state.miniflux, runtime)
            except Exception as exc:
                raise HTTPException(502, f"Sync failed: {type(exc).__name__}")
        return {"refreshed": refreshed, "synced_at": runtime.last_sync.isoformat()}

    @api.get("/curate")
    async def curate(request: Request):
        uid = await ensure_synced(request)
        pool = request.app.state.pool
        layers = await feed_layers(pool)
        feeds = await miniflux_db.feeds(pool, uid)
        latest = {p["feed_id"]: p for p in await miniflux_db.recent_posts_per_feed(
            pool, uid, [f["id"] for f in feeds], per_feed=1)}
        return {"feeds": [{
            "feed_id": f["id"], "title": f["title"], "category": f["category_title"],
            "layer": layers.get(f["id"], "following"), "hidden": f["hidden"],
            "last_post_at": latest[f["id"]]["published_at"].isoformat() if f["id"] in latest else None,
        } for f in feeds]}

    @api.post("/sessions/revoke")
    async def revoke_sessions(request: Request, response: Response):
        """Sign out everywhere (decision 015)."""
        await auth.end_all_sessions(request.app.state.pool)
        response.delete_cookie(auth.COOKIE, path="/")
        return {"ok": True}

    app.include_router(api)
    return app
