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


def _server_class():
    import uvicorn

    class Server(uvicorn.Server):
        """uvicorn's server, waking once a second instead of ten times.

        Between requests, uvicorn's main loop only refreshes the Date header (once a second) and
        checks whether to stop. Waking every 0.1 s for that was most of niceflux's idle CPU. Now it
        still stops within a second.
        """

        async def main_loop(self) -> None:
            # A counter of 0 makes on_tick refresh the Date header every time it runs.
            while not await self.on_tick(0):
                await asyncio.sleep(1)

    return Server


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
        config = uvicorn.Config("niceflux.main:create_app", factory=True, host=settings.host,
                                port=settings.port, proxy_headers=True, forwarded_allow_ips="*")
        _server_class()(config).run()
    elif command == "sync":
        print(json.dumps(asyncio.run(_sync_once())))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
