import asyncio
import logging
import os

import httpx

log = logging.getLogger(__name__)
INTERVAL_SECONDS = 9 * 60


async def keep_awake_loop() -> None:
    base = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not base:
        return
    url = f"{base}/api/"
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            await asyncio.sleep(INTERVAL_SECONDS)
            try:
                await client.get(url)
            except httpx.HTTPError as exc:
                log.warning("keep-awake ping failed: %s", exc)
