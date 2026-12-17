"""The web app: startup, background jobs and HTTP routes."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import resources

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from . import __version__, db, miniflux_db
from .config import Settings
from .miniflux_api import MinifluxClient
from .sync import FEED_SYNC_MINUTES, sync_feeds

log = logging.getLogger("niceflux")

RETRY_SECONDS = 60  # after a failed sync (Miniflux down, say), try again sooner than the usual interval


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
    index_html = resources.files("niceflux").joinpath("static/index.html").read_text()

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index():
        return index_html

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

    return app
