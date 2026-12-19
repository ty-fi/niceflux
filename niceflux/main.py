"""The web app: niceflux's API and overlay under /niceflux/, and a pass-through proxy to Nextflux for
everything else, adding the overlay's script to Nextflux's page (decisions 021, 028)."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from importlib import resources

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from . import __version__, auth, db, miniflux_db, setup, signals, views
from .config import Settings
from .db import LAYERS
from .home import build_home
from .layers import UnknownFeed, feed_layers, set_layer
from .miniflux_api import MinifluxClient
from .readeck import ReadeckClient
from .reads import READ_POLL_MINUTES, poll_reads
from .sync import FEED_SYNC_MINUTES, sync_feeds

log = logging.getLogger("niceflux")

PREFIX = "/niceflux"
RETRY_SECONDS = 60          # after a failed sync (Miniflux down, say), try again sooner than usual
ICON_CACHE_SECONDS = 86400  # feed icons rarely change (036)
REFRESH_MIN_SECONDS = 60    # a manual sync asks Miniflux to fetch at most once a minute (019)
STATIC = resources.files("niceflux").joinpath("static")
OVERLAY_TAGS = (f'<link rel="stylesheet" href="{PREFIX}/overlay.css">'
                f'<script type="module" src="{PREFIX}/overlay.js"></script>')
# Headers that describe one hop, not the resource; never passed through the proxy.
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
               "trailers", "transfer-encoding", "upgrade", "host", "content-length"}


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
    last_read_poll: datetime | None = None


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


async def run_read_poll(pool, runtime: Runtime) -> dict:
    result = await poll_reads(pool, runtime.user_id)
    runtime.last_read_poll = datetime.now(timezone.utc)
    return result


async def poll_reads_forever(pool, runtime: Runtime, lock: asyncio.Lock) -> None:
    """Every few minutes, log reads made anywhere in Miniflux (decision 007)."""
    while True:
        try:
            if runtime.user_id is not None and not runtime.schema_error:
                async with lock:
                    result = await run_read_poll(pool, runtime)
                if result["logged"]:
                    log.info("read poll: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("read poll failed: %s: %s", type(exc).__name__, exc)
        await asyncio.sleep(READ_POLL_MINUTES * 60)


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


def inject_overlay(html: str) -> str:
    """Add the overlay's stylesheet and script to Nextflux's page, once."""
    if f"{PREFIX}/overlay.js" in html:
        return html
    match = re.search(r"</head>", html, flags=re.IGNORECASE)
    if match:
        return html[:match.start()] + OVERLAY_TAGS + html[match.start():]
    return OVERLAY_TAGS + html


class Login(BaseModel):
    username: str | None = None
    password: str | None = None
    token: str | None = None


class LayerChange(BaseModel):
    layer: str


class SetupAssignment(BaseModel):
    feed_id: int
    layer: str


class SetupApply(BaseModel):
    feeds: list[SetupAssignment]


class PostRef(BaseModel):
    id: int
    feed_id: int


class Dismiss(BaseModel):
    posts: list[PostRef]
    source: str | None = None


class Rating(BaseModel):
    rating: int
    feed_id: int


class Event(BaseModel):
    kind: str
    entry_id: int
    feed_id: int
    source: str | None = None
    value: int | None = None


class Events(BaseModel):
    events: list[Event]


def create_app(settings: Settings | None = None, *, miniflux_transport=None, http_transport=None) -> FastAPI:
    """`http_transport` replaces the network for requests to Nextflux (tests)."""
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = await db.open_pool(settings.database_url)
        await db.migrate(app.state.pool)
        app.state.icons = {}  # feed id -> (fetched at, (media type, bytes) or None)
        app.state.readeck = (ReadeckClient(settings.readeck_url, settings.readeck_token,
                                           internal_url=settings.readeck_internal_url, transport=http_transport)
                             if settings.readeck_url and settings.readeck_token else None)
        app.state.miniflux = MinifluxClient(settings.miniflux_url, settings.miniflux_api_key,
                                            transport=miniflux_transport)
        app.state.runtime = Runtime()
        app.state.sync_lock = asyncio.Lock()
        app.state.login_limiter = auth.LoginLimiter()
        app.state.upstream = httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5), transport=http_transport,
                                               follow_redirects=False)
        tasks = [
            asyncio.create_task(sync_forever(app.state.pool, app.state.miniflux, app.state.runtime,
                                             app.state.sync_lock)),
            asyncio.create_task(poll_reads_forever(app.state.pool, app.state.runtime, app.state.sync_lock)),
        ]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await app.state.upstream.aclose()
            if app.state.readeck:
                await app.state.readeck.aclose()
            await app.state.miniflux.aclose()
            await app.state.pool.close()

    app = FastAPI(title="niceflux", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None)

    # ---- public: health, the overlay's files, configuration, sign-in ----

    @app.get("/healthz")
    async def healthz(request: Request):
        runtime: Runtime = request.app.state.runtime
        try:
            async with request.app.state.pool.connection() as conn:
                await conn.execute("SELECT 1")
            database_ok = True
        except Exception:
            database_ok = False
        nextflux_ok = None
        if settings.nextflux_upstream:
            try:
                resp = await request.app.state.upstream.get(settings.nextflux_upstream + "/", timeout=5)
                nextflux_ok = resp.status_code < 500
            except httpx.HTTPError:
                nextflux_ok = False
        healthy = database_ok and runtime.miniflux_ok and not runtime.schema_error and nextflux_ok is not False
        body = {
            "status": "ok" if healthy else "degraded",
            "version": __version__,
            "database": database_ok,
            "miniflux": {"ok": runtime.miniflux_ok, "error": runtime.miniflux_error},
            "nextflux": {"ok": nextflux_ok, "upstream": settings.nextflux_upstream},
            "overlay": settings.overlay,
            "schema": {
                "version": runtime.schema_version,
                "supported": runtime.schema_supported,
                "error": "Miniflux schema changed: " + runtime.schema_error if runtime.schema_error else None,
            },
            "last_sync": runtime.last_sync.isoformat() if runtime.last_sync else None,
        }
        # Only a dead database fails the container healthcheck; the rest is reported, not fatal.
        return JSONResponse(body, status_code=200 if database_ok else 503)

    def static_file(name: str, media_type: str):
        async def serve():
            return FileResponse(str(STATIC.joinpath(name)), media_type=media_type,
                                headers={"Cache-Control": "no-cache"})
        return serve

    app.get(f"{PREFIX}/overlay.js", include_in_schema=False)(static_file("overlay.js", "text/javascript"))
    app.get(f"{PREFIX}/overlay.css", include_in_schema=False)(static_file("overlay.css", "text/css"))

    @app.get(f"{PREFIX}/config")
    async def config():
        """Whether the overlay should run. Checked by the overlay itself, so a cached Nextflux page
        that still carries the script obeys NICEFLUX_OVERLAY=off too."""
        return {"overlay": settings.overlay, "version": __version__,
                "readeck": bool(settings.readeck_url and settings.readeck_token)}

    @app.post(f"{PREFIX}/login")
    async def login(body: Login, request: Request, response: Response):
        """Sign in with Miniflux credentials: a username and password, or an API token (015, 026)."""
        limiter: auth.LoginLimiter = request.app.state.login_limiter
        client_key = request.client.host if request.client else "unknown"
        if limiter.blocked(client_key):
            raise HTTPException(429, "Too many failed sign-ins. Wait a minute and try again.")
        if not body.token and not (body.username and body.password):
            raise HTTPException(422, "Send a username and password, or an API token.")
        miniflux: MinifluxClient = request.app.state.miniflux
        try:
            user = await miniflux.check_login(body.username, body.password, token=body.token)
            owner_id = request.app.state.runtime.user_id or (await miniflux.me())["id"]
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't reach Miniflux: {type(exc).__name__}")
        if user is None:
            limiter.failed(client_key)
            raise HTTPException(401, "Miniflux didn't accept those credentials.")
        if user["id"] != owner_id:
            limiter.failed(client_key)
            raise HTTPException(403, "This niceflux belongs to a different Miniflux user.")
        token = await auth.create_session(request.app.state.pool)
        response.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_DAYS * 86400, path=PREFIX,
                            httponly=True, secure=True, samesite="lax")
        return {"ok": True}

    @app.post(f"{PREFIX}/logout")
    async def logout(request: Request, response: Response):
        await auth.end_session(request.app.state.pool, request.cookies.get(auth.COOKIE))
        response.delete_cookie(auth.COOKIE, path=PREFIX)
        return {"ok": True}

    # ---- the API: needs a session ----

    api = APIRouter(prefix=f"{PREFIX}/api", dependencies=[Depends(auth.require_session)])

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
        body["suggestion"] = None  # suggestions arrive in M4
        return body

    @api.get("/stream")
    async def get_stream(request: Request):
        uid = await ensure_synced(request)
        return await views.stream(request.app.state.pool, settings, uid)

    @api.get("/digests")
    async def get_digests(request: Request):
        uid = await ensure_synced(request)
        return await views.digests(request.app.state.pool, uid, request.app.state.runtime.timezone,
                                   weeks=settings.digest_weeks)

    @api.get("/digests/{category_id}")
    async def get_digest(category_id: int, request: Request, week: date | None = None):
        uid = await ensure_synced(request)
        body = await views.digest(request.app.state.pool, uid, request.app.state.runtime.timezone,
                                  category_id, week, weeks=settings.digest_weeks)
        if body is None:
            raise HTTPException(404, "no such category")
        return body

    @api.get("/readeck")
    async def readeck_unread(request: Request):
        """Readeck's unread and partly read bookmarks (038). 404 when Readeck isn't set up."""
        client = request.app.state.readeck
        if client is None:
            raise HTTPException(404, "Readeck isn't set up")
        try:
            bookmarks = await client.unread()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(502, f"Readeck answered {exc.response.status_code}")
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't reach Readeck: {type(exc).__name__}")
        return {"bookmarks": bookmarks, "url": client.public_url}

    @api.get("/history")
    async def get_history(request: Request, offset: int = 0):
        uid = await ensure_synced(request)
        return await views.history(request.app.state.pool, uid, max(0, offset))

    @api.post("/digests/{category_id}/opened")
    async def opened_digest(category_id: int, week: date, request: Request):
        await views.open_digest(request.app.state.pool, category_id, week, weeks=settings.digest_weeks)
        return {"ok": True}

    @api.get("/feeds/{feed_id}")
    async def get_feed(feed_id: int, request: Request):
        """One feed's layer and reading record: the feed strip (023) and the reader's chip (025)."""
        uid = await ensure_synced(request)
        body = await views.blog(request.app.state.pool, uid, feed_id)
        if body is None:
            raise HTTPException(404, "no such feed")
        posts = body.pop("posts")
        body["squares"] = [p["how"] if p["read"] else "unread" for p in posts[:views.CURATE_RECENT_POSTS]]
        body["suggestion"] = None  # suggestions arrive in M4
        return body

    @api.get("/feeds/{feed_id}/icon")
    async def feed_icon(feed_id: int, request: Request):
        """The feed's favicon from Miniflux, kept in memory for a day (036). 404 when there's none."""
        cache: dict = request.app.state.icons
        hit = cache.get(feed_id)
        if hit is None or time.monotonic() - hit[0] > ICON_CACHE_SECONDS:
            try:
                icon = await request.app.state.miniflux.feed_icon(feed_id)
            except httpx.HTTPError:
                raise HTTPException(502, "couldn't fetch the icon from Miniflux")
            hit = (time.monotonic(), icon)
            cache[feed_id] = hit
        if hit[1] is None:
            raise HTTPException(404, "no icon")
        media_type, content = hit[1]
        return Response(content, media_type=media_type, headers={"Cache-Control": "private, max-age=86400"})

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

    @api.delete("/feeds/{feed_id}")
    async def unsubscribe(feed_id: int, request: Request):
        """Unsubscribe in Miniflux, which also deletes the feed's posts. The overlay confirms first."""
        try:
            await request.app.state.miniflux.delete_feed(feed_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(404, "no such feed")
            raise HTTPException(502, f"Miniflux answered {exc.response.status_code}")
        async with request.app.state.sync_lock:
            await run_sync(request.app.state.pool, request.app.state.miniflux, request.app.state.runtime)
        return {"ok": True}

    @api.get("/curate")
    async def curate(request: Request):
        uid = await ensure_synced(request)
        return await views.curate(request.app.state.pool, uid)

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

    @api.get("/posts/{entry_id}")
    async def get_post(entry_id: int, request: Request):
        """What the reader controls need for one post (025): its feed, the feed's layer, the rating."""
        uid = await ensure_synced(request)
        post = await miniflux_db.entry_feed(request.app.state.pool, uid, entry_id)
        if post is None:
            raise HTTPException(404, "Miniflux doesn't have that post.")
        layers = await feed_layers(request.app.state.pool)
        state = (await signals.post_states(request.app.state.pool, [entry_id])).get(entry_id) or {}
        return {"id": entry_id, "feed_id": post["feed_id"], "feed_title": post["feed_title"],
                "layer": layers.get(post["feed_id"], "following"), "rating": state.get("rating")}

    @api.put("/posts/{entry_id}/rating")
    async def put_rating(entry_id: int, body: Rating, request: Request):
        if body.rating not in (1, 0, -1):
            raise HTTPException(422, "rating is 1, 0 or -1")
        await signals.rate(request.app.state.pool, entry_id, body.feed_id, body.rating)
        return {"entry_id": entry_id, "rating": body.rating or None}

    @api.post("/dismiss")
    async def dismiss(body: Dismiss, request: Request):
        """Sent after the Undo toast closes (decisions 011, 029)."""
        try:
            await signals.dismiss(request.app.state.pool, request.app.state.miniflux,
                                  [p.model_dump() for p in body.posts], body.source)
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Couldn't mark read in Miniflux: {type(exc).__name__}")
        return {"ok": True}

    @api.post("/events")
    async def events(body: Events, request: Request):
        stored = await signals.record_events(request.app.state.pool, [e.model_dump() for e in body.events])
        # Nextflux marks a post read only when it's clicked in Nextflux's own list. Posts niceflux
        # opens arrive by address, so niceflux marks them read itself (031).
        opened = sorted({e.entry_id for e in body.events if e.kind == "open"})
        if opened:
            try:
                await request.app.state.miniflux.mark_read(opened)
            except Exception as exc:
                log.warning("marking opened posts read failed: %s: %s", type(exc).__name__, exc)
        return {"stored": stored}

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
                await run_read_poll(request.app.state.pool, runtime)
            except Exception as exc:
                raise HTTPException(502, f"Sync failed: {type(exc).__name__}")
        return {"refreshed": refreshed, "synced_at": runtime.last_sync.isoformat()}

    @api.post("/sessions/revoke")
    async def revoke_sessions(request: Request, response: Response):
        """Sign out everywhere (decision 015)."""
        await auth.end_all_sessions(request.app.state.pool)
        response.delete_cookie(auth.COOKIE, path=PREFIX)
        return {"ok": True}

    app.include_router(api)

    # ---- everything else: Nextflux, passed through (028) ----

    @app.api_route(f"{PREFIX}/{{rest:path}}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
                   include_in_schema=False)
    async def niceflux_not_found(rest: str):
        raise HTTPException(404, "Not found")

    @app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
                   include_in_schema=False)
    async def nextflux(path: str, request: Request):
        upstream = settings.nextflux_upstream
        if not upstream:
            return PlainTextResponse(
                "niceflux is running, but NEXTFLUX_UPSTREAM isn't set, so there's no Nextflux to show. "
                "See /healthz.", status_code=503)
        url = f"{upstream}/{path}"
        if request.url.query:
            url += "?" + request.url.query
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_HEADERS}
        # The page itself must arrive uncompressed so the script can be added; other files stream as-is.
        if settings.overlay and request.method == "GET":
            headers["accept-encoding"] = "identity"
        client: httpx.AsyncClient = request.app.state.upstream
        try:
            req = client.build_request(request.method, url, headers=headers, content=await request.body())
            resp = await client.send(req, stream=True)
        except httpx.HTTPError as exc:
            log.warning("Nextflux unreachable at %s: %s", upstream, exc)
            return PlainTextResponse(f"niceflux couldn't reach Nextflux ({type(exc).__name__}).", status_code=502)

        out_headers = {k: v for k, v in resp.headers.items() if k.lower() not in HOP_HEADERS}
        is_page = (resp.headers.get("content-type", "").startswith("text/html") and resp.status_code == 200
                   and not resp.headers.get("content-encoding"))
        if settings.overlay and is_page and request.method == "GET":
            body = await resp.aread()
            await resp.aclose()
            html = inject_overlay(body.decode(resp.encoding or "utf-8", errors="replace"))
            for name in ("etag", "last-modified"):
                out_headers.pop(name, None)
            out_headers["cache-control"] = "no-cache"
            return Response(html.encode("utf-8"), status_code=resp.status_code, headers=out_headers,
                            media_type="text/html; charset=utf-8")
        try:
            body = resp.content  # already in memory (small or mocked responses): send it as is
        except httpx.ResponseNotRead:
            return StreamingResponse(resp.aiter_raw(), status_code=resp.status_code, headers=out_headers,
                                     background=BackgroundTask(resp.aclose))
        await resp.aclose()
        return Response(body, status_code=resp.status_code, headers=out_headers)

    return app
