"""niceflux command line.

    python -m niceflux serve      run the web app (default)
    python -m niceflux sync       sync feeds from Miniflux once, then exit
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys

from . import db
from .config import Settings
from .miniflux_api import MinifluxClient
from .sync import sync_feeds


async def _sync_once() -> dict:
    settings = Settings.from_env()
    pool = await db.open_pool(settings.database_url)
    client = MinifluxClient(settings.miniflux_url, settings.miniflux_api_key)
    try:
        await db.migrate(pool)
        me = await client.me()
        return await sync_feeds(pool, me["id"])
    finally:
        await client.aclose()
        await pool.close()


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    command = argv[0] if argv else "serve"
    if command == "serve":
        import uvicorn

        settings = Settings.from_env()
        uvicorn.run("niceflux.main:create_app", factory=True, host=settings.host, port=settings.port,
                    proxy_headers=True, forwarded_allow_ips="*")
    elif command == "sync":
        print(json.dumps(asyncio.run(_sync_once())))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
