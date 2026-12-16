"""StepStone DE scraper — Playwright-based extraction of /stellenangebote-- job links.

StepStone renders job listings server-side. Each posting has a direct link of
the form /stellenangebote--<title-slug>--<id>-inline.html that carries the
job title as its link text. The scraper loads the search page, waits for these
links to appear, then collects title + URL + location per card.

Pagination uses the ?siteId=250&page=N query parameter that StepStone itself
places on the "next page" button.
"""
from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import urlparse, urljoin, urlencode, urlunparse, parse_qs, urlencode as _ue

from backend.scraper._shared.browser import _get_browser, _new_page, _close_page
from backend.scraper._shared.filters import _validate_job
from backend.scraper._shared.urls import host_matches

logger = logging.getLogger("jobnavigator.scraper.ats.stepstone")

_PAGE_SIZE = 25          # StepStone shows ~25 results per page
_MAX_PAGES  = 20         # safety cap (500 jobs)
_WAIT_SEL   = 'a[href*="stellenangebote--"]'
_WAIT_MS    = 15_000


def is_stepstone(url: str) -> bool:
    """True for any stepstone.de URL."""
    return host_matches(url, "stepstone.de")


def _build_page_url(base_url: str, page: int) -> str:
    """Return the URL for the Nth page (1-based)."""
    parsed = urlparse(base_url)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    qs["siteId"] = ["250"]
    if page > 1:
        qs["page"] = [str(page)]
    else:
        qs.pop("page", None)
    new_query = _ue({k: v[0] for k, v in qs.items()}, doseq=False)
    return urlunparse(parsed._replace(query=new_query))


_EXTRACT_JS = """\
() => {
    const links = document.querySelectorAll('a[href*="stellenangebote--"]');
    const seen = new Set();
    const results = [];
    for (const a of links) {
        const href = a.href;
        if (seen.has(href)) continue;
        seen.add(href);
        const title = (a.innerText || a.textContent || '').trim();
        // Walk up to find the card container.
        let card = a.parentElement;
        for (let i = 0; i < 8 && card; i++) {
            if (card.tagName === 'ARTICLE' || card.tagName === 'LI' ||
                (card.tagName === 'DIV' && card.children.length > 1)) {
                break;
            }
            card = card.parentElement;
        }
        // Location: common test-id patterns StepStone uses.
        let location = '';
        if (card) {
            const locEl = card.querySelector(
                '[data-at*="location"], [class*="location-label"], [class*="job-location"]'
            );
            if (locEl) location = (locEl.innerText || '').trim();
        }
        // Company: try common patterns; fall back to parsing the URL slug.
        let company = '';
        if (card) {
            const coEl = card.querySelector(
                '[data-at*="company"], [data-at*="employer"], [class*="company-name"]'
            );
            if (coEl) company = (coEl.innerText || '').trim();
        }
        if (!company) {
            // Parse from URL: /stellenangebote--<slug>--<id>-inline.html
            const m = href.match(/stellenangebote--(.+)--\\d+-inline\\.html/);
            if (m) {
                // Company is typically at the end of the slug after the last
                // well-known corporate-suffix token.
                const slug = m[1];
                const parts = slug.split('-');
                const suffixes = ['GmbH', 'AG', 'KG', 'SE', 'eG', 'mbH', 'Ltd', 'Inc'];
                let sfxIdx = -1;
                for (let i = parts.length - 1; i >= 0; i--) {
                    if (suffixes.some(s => parts[i] === s || parts[i].startsWith(s))) {
                        sfxIdx = i;
                        break;
                    }
                }
                if (sfxIdx > 0) {
                    // Find where the company name starts (heuristic: after location).
                    // We take the last segment after the second-to-last '--' occurrence.
                    company = parts.slice(Math.max(0, sfxIdx - 4), sfxIdx + 1).join(' ');
                }
            }
        }
        results.push({ href, title, location, company });
    }
    return results;
}
"""


async def scrape(
    url: str,
    debug: bool = False,
    max_pages: int | None = None,
) -> list[dict] | tuple:
    """Scrape StepStone job listings from a search results URL.

    If `url` is the bare homepage (`/jobs/` with no path keyword), returns
    whatever jobs the page already shows (usually 0–25 featured postings).
    For useful results the URL should contain a search term in the path, e.g.
    ``https://www.stepstone.de/jobs/software-engineer/``.
    """
    page_cap = max_pages if (max_pages and max_pages > 0) else _MAX_PAGES

    jobs: list[dict] = []
    rejected: list[dict] = []
    seen_urls: set[str] = set()

    pw, browser = await _get_browser()
    page = None
    try:
        page = await _new_page(browser)

        for page_num in range(1, page_cap + 1):
            page_url = _build_page_url(url, page_num)
            logger.info("StepStone: loading page %d → %s", page_num, page_url)

            try:
                await page.goto(page_url, wait_until="domcontentloaded", timeout=30_000)
            except Exception as exc:
                logger.warning("StepStone: navigation failed on page %d: %s", page_num, exc)
                break

            # Wait for the first actual job link to appear.
            try:
                await page.wait_for_selector(_WAIT_SEL, timeout=_WAIT_MS)
            except Exception:
                logger.info("StepStone: no job links on page %d (end of results)", page_num)
                break

            cards = await page.evaluate(_EXTRACT_JS)
            if not cards:
                logger.info("StepStone: 0 cards extracted on page %d", page_num)
                break

            page_new = 0
            for card in cards:
                href = card.get("href") or ""
                title = (card.get("title") or "").strip()
                location = (card.get("location") or "").strip() or None
                company = (card.get("company") or "").strip() or None

                if href in seen_urls:
                    continue
                seen_urls.add(href)

                reason = _validate_job(title, href)
                if reason is None:
                    jobs.append({
                        "title": title,
                        "url": href,
                        "location": location,
                        "company": company,
                    })
                    page_new += 1
                elif debug:
                    rejected.append({
                        "title": title,
                        "url": href,
                        "selector": "stepstone",
                        "reason": reason,
                    })

            logger.info(
                "StepStone: page %d — %d cards, %d new (total kept=%d)",
                page_num, len(cards), page_new, len(jobs),
            )

            if len(cards) < _PAGE_SIZE:
                # Last page has fewer than a full set of results.
                break

            await asyncio.sleep(0.5)

    except Exception as exc:
        logger.error("StepStone scraper error: %s", exc)
        if debug:
            rejected.append({"title": "(error)", "url": url,
                             "selector": "stepstone", "reason": str(exc)})
    finally:
        if page:
            await _close_page(page)
        await browser.close()
        await pw.stop()

    logger.info("StepStone: %d jobs kept, %d rejected", len(jobs), len(rejected))
    if debug:
        return jobs, rejected
    return jobs
