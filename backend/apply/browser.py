"""The browser of the worker (ADR-0001). Chromium runs for one job only and always closes.

No state stays between two jobs, thus no account sees the cookies of a different account. The
worker does not hide the automation: no stealth arguments and no false user agent.
"""
import asyncio
from contextlib import asynccontextmanager

from playwright.async_api import async_playwright


@asynccontextmanager
async def _playwright():
    """`async_playwright()` that also stops its driver process if the start is cancelled."""
    manager = async_playwright()
    start = asyncio.ensure_future(manager.__aenter__())
    try:
        playwright = await asyncio.shield(start)
    except asyncio.CancelledError:
        await asyncio.gather(start, return_exceptions=True)
        if not start.cancelled() and start.exception() is None:
            await manager.__aexit__(None, None, None)
        raise
    try:
        yield playwright
    finally:
        await manager.__aexit__(None, None, None)


async def run_job(job, *, timeout: float):
    """`await job(page)` in a new Chromium. After `timeout` seconds it raises TimeoutError."""
    async with asyncio.timeout(timeout):
        async with _playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            try:
                context = await browser.new_context(service_workers="block")
                return await job(await context.new_page())
            finally:
                await browser.close()
