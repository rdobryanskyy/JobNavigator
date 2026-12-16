"""Microsoft Careers scraper — uses the internal Eightfold PCSX search API.

One Playwright page load establishes the session cookies; all subsequent
pages are fetched with httpx directly (no browser needed per page).  This
is much faster than clicking through 200+ Playwright pages.

The API: GET /api/pcsx/search?domain=microsoft.com&query=&location=&start=N&
returns {data: {positions: [...], count: N}} where count is the total.
"""
from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlparse

import httpx

from backend.scraper._shared.browser import _get_browser, _new_page, _close_page
from backend.scraper._shared.filters import _validate_job
from backend.scraper._shared.urls import host_matches

logger = logging.getLogger("jobnavigator.scraper.ats.microsoft")

_API_PATH = "/api/pcsx/search"
_PAGE_SIZE = 10
_MAX_POSITIONS = 5000   # safety cap


def is_microsoft(url: str) -> bool:
    """True for the Microsoft careers search page."""
    return host_matches(url, "apply.careers.microsoft.com")


def _job_url(base: str, position: dict) -> str:
    """Build the full job URL from positionUrl or id."""
    pos_url = (position.get("positionUrl") or "").strip()
    if pos_url:
        if pos_url.startswith("http"):
            return pos_url
        # relative path
        parsed = urlparse(base)
        return f"{parsed.scheme}://{parsed.netloc}{pos_url}"
    pid = position.get("id") or position.get("atsJobId") or ""
    if pid:
        return f"https://apply.careers.microsoft.com/careers/job/{pid}"
    return ""


def _location_of(position: dict) -> str | None:
    """Human-readable location from the locations array."""
    locs = position.get("locations") or position.get("standardizedLocations") or []
    if not locs:
        return None
    parts = []
    for loc in locs:
        if isinstance(loc, dict):
            city = loc.get("city") or ""
            country = loc.get("country") or ""
            region = loc.get("state") or loc.get("region") or ""
            pieces = [x for x in [city, region, country] if x]
            if pieces:
                parts.append(", ".join(pieces))
        elif isinstance(loc, str) and loc.strip():
            parts.append(loc.strip())
    return "; ".join(parts) or None


async def _get_session_cookies(url: str) -> dict[str, str]:
    """Load the careers page once to get session cookies."""
    pw, browser = await _get_browser()
    page = await _new_page(browser)
    cookies: dict[str, str] = {}
    try:
        await page.goto(url, wait_until="networkidle", timeout=30_000)
        await asyncio.sleep(2)
        for c in await page.context.cookies():
            cookies[c["name"]] = c["value"]
        logger.info(f"Microsoft: got {len(cookies)} session cookies")
    except Exception as exc:
        logger.warning(f"Microsoft: session page load failed — {exc}")
    finally:
        await _close_page(page)
        await browser.close()
        await pw.stop()
    return cookies


async def scrape(url: str, debug: bool = False, max_pages: int | None = None) -> list[dict] | tuple:
    """Fetch all Microsoft job listings via the PCSX search API.

    One Playwright load per scrape to get session cookies; all pages are then
    fetched with httpx.  Respects max_pages (default: unlimited up to 5 000).
    """
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    api_url = f"{base}{_API_PATH}"

    cookies = await _get_session_cookies(url)
    if not cookies:
        logger.error("Microsoft: no session cookies — cannot call PCSX API")
        if debug:
            return [], [{"title": "(none)", "url": url, "selector": "microsoft_pcsx", "reason": "no session cookies"}]
        return []

    # Build headers that mirror what the browser sends
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": url,
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "X-Requested-With": "XMLHttpRequest",
    }

    jobs: list[dict] = []
    rejected: list[dict] = []
    total: int | None = None
    page_cap = (max_pages * _PAGE_SIZE) if (max_pages and max_pages > 0) else _MAX_POSITIONS

    async with httpx.AsyncClient(
        timeout=30,
        follow_redirects=True,
        cookies=cookies,
        headers=headers,
    ) as client:
        start = 0
        while True:
            params = {
                "domain": "microsoft.com",
                "query": "",
                "location": "",
                "start": str(start),
            }
            try:
                resp = await client.get(api_url, params=params)
            except Exception as exc:
                logger.error(f"Microsoft PCSX API error at start={start}: {exc}")
                break

            if resp.status_code != 200:
                logger.warning(f"Microsoft PCSX API returned {resp.status_code} at start={start}")
                break

            try:
                body = resp.json()
            except Exception as exc:
                logger.warning(f"Microsoft PCSX: JSON parse error at start={start}: {exc}")
                break

            data = body.get("data") or {}
            positions = data.get("positions") or []

            if total is None:
                total = data.get("count") or 0
                logger.info(f"Microsoft: total positions on site = {total}")

            if not positions:
                break

            for p in positions:
                title = (p.get("name") or "").strip()
                job_url = _job_url(base, p)
                reason = _validate_job(title, job_url)
                if reason is None:
                    jobs.append({
                        "title": title,
                        "url": job_url,
                        "location": _location_of(p),
                    })
                elif debug:
                    rejected.append({
                        "title": title,
                        "url": job_url,
                        "selector": "microsoft_pcsx",
                        "reason": reason,
                    })

            start += len(positions)
            logger.info(f"Microsoft: fetched {start} / {total or '?'} positions so far")

            if len(positions) < _PAGE_SIZE:
                break
            if start >= (total or 0):
                break
            if start >= page_cap:
                logger.info(f"Microsoft: reached page cap at {start} positions")
                break

            await asyncio.sleep(0.5)   # be polite to the API

    logger.info(f"Microsoft PCSX: {len(jobs)} jobs kept, {len(rejected)} rejected")
    if debug:
        return jobs, rejected
    return jobs
