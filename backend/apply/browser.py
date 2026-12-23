"""The browser of the worker (ADR-0001). Chromium runs for one job only and always closes.

No state stays between two jobs, thus no account sees the cookies of a different account. The
worker does not hide the automation: no stealth arguments and no false user agent.
"""
import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urljoin, urlsplit

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

MAX_REDIRECTS = 5


class OriginChanged(Exception):
    """The site sends the browser to a different host."""


def _origin(url: str) -> tuple:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


async def open_page(page, url: str):
    """The response of `url`. A redirect to a different origin gets no request at all.

    A browser follows a redirect without a new check, and the target can be a private address or
    a host that the Job Seeker did not see. OriginChanged: the page did not open.
    """
    refused = []

    async def examine(route):
        request = route.request
        if not request.is_navigation_request() or request.frame != page.main_frame:
            return await route.continue_()
        target = request.url
        try:
            for _ in range(MAX_REDIRECTS + 1):
                response = await route.fetch(url=target, max_redirects=0)
                location = response.headers.get("location")
                if not (300 <= response.status < 400 and location):
                    return await route.fulfill(response=response)
                target = urljoin(target, location)
                if _origin(target) != _origin(url):
                    refused.append(target)
                    break
        except PlaywrightError:
            pass   # `goto` gives the error
        await route.abort()

    await page.route("**/*", examine)
    try:
        return await page.goto(url)
    except PlaywrightError:
        if refused:
            raise OriginChanged("the form has a redirect to a different host") from None
        raise
    finally:
        await page.unroute("**/*", examine)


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
