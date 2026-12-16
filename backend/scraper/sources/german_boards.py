"""German job board source: Arbeitsagentur REST API and Playwright-based scrapers.

Integrates with the standard JobNavigator search pipeline. The search mode
``german_boards`` routes here. Each board is a Board object; the user picks
boards in the search editor's ``sources`` field.

Supported boards:
- arbeitsagentur: German Federal Employment Agency REST API (no key needed)
- stepstone: Playwright scraper with JSON-LD extraction
- jobware: Playwright scraper with JSON-LD extraction
- xing: Playwright scraper with HTML pattern matching
- Generic boards (kimeta, metajob, karrieresprung, etc.): Playwright + JSON-LD/HTML
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from typing import Any, Optional

import httpx
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from backend.models.db import Search
from backend.scraper._shared.html_text import html_to_text
from backend.scraper._shared.job_boards import (
    Board, BoardError, iso_from_ts, make_row, term_of, too_old,
)

logger = logging.getLogger("jobnavigator.scraper.sources.german_boards")

_TIMEOUT_MS = 30_000
_NAV_TIMEOUT_MS = 45_000
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
_ARBEITSAGENTUR_API = (
    "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs"
)
_ARBEITSAGENTUR_HEADERS = {
    "X-API-Key": "jobboerse-jobsuche",
    "Accept": "application/json",
}

# --- JSON-LD extraction helpers ---------------------------------------------


def _is_job_posting(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    t = obj.get("@type", "")
    return "JobPosting" in (t if isinstance(t, list) else [t])


def _extract_jsonld(html: str) -> list[dict]:
    """Extract all schema.org JobPosting objects from JSON-LD script blocks."""
    soup = BeautifulSoup(html, "lxml")
    jobs: list[dict] = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        items: list[Any] = data if isinstance(data, list) else [data]
        for item in items:
            if item.get("@type") in ("ItemList", "SearchResultsPage"):
                for el in item.get("itemListElement", []):
                    inner = el.get("item", el)
                    if _is_job_posting(inner):
                        jobs.append(inner)
            elif _is_job_posting(item):
                jobs.append(item)
    return jobs


def _normalize_jsonld(item: dict, source_url: str, board_key: str) -> dict:
    """Convert a schema.org JobPosting to a make_row dict."""
    org = item.get("hiringOrganization") or {}
    company = (
        org.get("name", "") if isinstance(org, dict) else str(org)
    ) or "Unknown"

    location = ""
    loc = item.get("jobLocation")
    if isinstance(loc, dict):
        addr = loc.get("address") or {}
        if isinstance(addr, dict):
            location = addr.get("addressLocality", "") or addr.get("addressRegion", "")
    elif isinstance(loc, list) and loc:
        addr = (loc[0].get("address") or {}) if isinstance(loc[0], dict) else {}
        location = addr.get("addressLocality", "") if isinstance(addr, dict) else ""

    sal_min = sal_max = None
    base_salary = item.get("baseSalary")
    if isinstance(base_salary, dict):
        val = base_salary.get("value") or {}
        if isinstance(val, dict):
            sal_min = val.get("minValue")
            sal_max = val.get("maxValue")

    source_id = item.get("identifier") or item.get("url") or str(uuid.uuid4())
    if isinstance(source_id, dict):
        source_id = source_id.get("value") or str(uuid.uuid4())

    desc_raw = item.get("description") or ""
    desc = html_to_text(desc_raw) if "<" in desc_raw else desc_raw

    return make_row(
        title=item.get("title") or "",
        company=company,
        url=item.get("url") or source_url,
        location=location or "",
        description=desc,
        salary_min=float(sal_min) if sal_min else None,
        salary_max=float(sal_max) if sal_max else None,
        ref=str(source_id)[:255],
    )


# --- HTML fallback extraction -----------------------------------------------

_CARD_SELECTORS = [
    "article[data-testid*='job']", "li[data-testid*='job']",
    "div[data-testid*='job']", "article[class*='job']",
    "div[class*='job-item']", "div[class*='JobCard']",
    "li[class*='job']", "div[class*='result-item']",
    "div[class*='stellenanzeige']", "article[class*='result']",
    "div[class*='job-listing']", "div[class*='JobTeaser']",
]
_COMPANY_SELECTORS = [
    "[class*='company']", "[class*='employer']",
    "[data-testid='company']", "[class*='arbeitgeber']",
]


def _extract_html_jobs(html: str, source_url: str, board_key: str) -> list[dict]:
    """Fallback: extract jobs from common HTML card patterns."""
    soup = BeautifulSoup(html, "lxml")
    cards: list[Any] = []
    for sel in _CARD_SELECTORS:
        cards = soup.select(sel)
        if cards:
            break

    rows = []
    for card in cards[:50]:
        title_el = (
            card.find(attrs={"data-testid": re.compile(r"title", re.I)})
            or card.select_one("h2,h3,h4,[class*='title'],[class*='Title']")
        )
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if len(title) < 3:
            continue

        company_el = None
        for sel in _COMPANY_SELECTORS:
            company_el = card.select_one(sel)
            if company_el and company_el.get_text(strip=True):
                break
        if not company_el:
            following_p = title_el.find_next("p")
            if following_p and card.__contains__(following_p):
                company_el = following_p
        company = (
            (company_el.get_text(strip=True) if company_el else "") or "Unknown"
        ).split("\n")[0].strip()[:100]

        link_el = card.find("a", href=True)
        href = link_el["href"] if link_el else ""
        if href and not href.startswith("http"):
            from urllib.parse import urljoin
            href = urljoin(source_url, href)

        rows.append(make_row(
            title=title,
            company=company,
            url=href or source_url,
            ref=href or f"{title}:{company}",
        ))
    return rows


# --- Playwright page fetch ---------------------------------------------------

async def _fetch_html(url: str, timeout_ms: int = _TIMEOUT_MS) -> str:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        try:
            ctx = await browser.new_context(
                user_agent=_UA,
                locale="de-DE",
                extra_http_headers={"Accept-Language": "de-DE,de;q=0.9"},
            )
            page = await ctx.new_page()
            page.set_default_timeout(timeout_ms)
            page.set_default_navigation_timeout(_NAV_TIMEOUT_MS)
            resp = await page.goto(url, wait_until="domcontentloaded")
            if resp and resp.status == 429:
                raise BoardError(f"Rate limited by {url} (HTTP 429).")
            if resp and resp.status >= 400:
                raise BoardError(f"HTTP {resp.status} from {url}.")
            try:
                await page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:
                pass
            return await page.content()
        finally:
            await browser.close()


# --- Playwright board (generic JSON-LD + HTML fallback) ---------------------

async def _playwright_list(
    _client: httpx.AsyncClient,
    search: Search,
    limit: int,
    board_url: str,
    board_key: str,
) -> list[dict]:
    """Load a German job board with Playwright and extract postings."""
    url = board_url
    term = term_of(search)
    if term and "?" in url:
        # URL already has search params — keep as-is.
        pass
    elif term:
        # Basic query param injection for boards that accept ?q= or ?was= style.
        for param in ("q", "query", "was", "search", "term"):
            if f"?{param}=" in url or f"&{param}=" in url:
                break
        # Do not append params unless the URL already contains a param key.

    html = await _fetch_html(url)
    jsonld = _extract_jsonld(html)
    if jsonld:
        rows = [_normalize_jsonld(j, url, board_key) for j in jsonld]
    else:
        rows = _extract_html_jobs(html, url, board_key)

    # Apply hours_old filter if set.
    rows = [r for r in rows if not too_old(r, search.hours_old)]
    return rows[:limit]


# --- Arbeitsagentur board ---------------------------------------------------

async def _arbeitsagentur_list(
    client: httpx.AsyncClient, search: Search, limit: int
) -> list[dict]:
    """Call the Bundesagentur für Arbeit REST API."""
    term = term_of(search)
    location = getattr(search, "location", "") or ""
    params: dict[str, Any] = {
        "was": term,
        "wo": location.split(",")[0].strip() if location else "",
        "angebotsart": 1,
        "size": min(limit, 100),
    }
    resp = await client.get(
        _ARBEITSAGENTUR_API,
        params=params,
        headers=_ARBEITSAGENTUR_HEADERS,
    )
    if resp.status_code == 429:
        raise BoardError("Arbeitsagentur rate limit reached (HTTP 429).")
    if resp.status_code == 403:
        raise BoardError("Arbeitsagentur API returned 403 — possible IP restriction.")
    resp.raise_for_status()
    postings = (resp.json() or {}).get("stellenangebote") or []
    rows = []
    for p in postings[:limit]:
        arbeitsort = p.get("arbeitsort") or {}
        city = arbeitsort.get("ort") or ""
        plz = arbeitsort.get("plz") or ""
        location_str = f"{city} {plz}".strip() if plz else city
        hash_id = p.get("hashId") or ""
        rows.append(make_row(
            title=p.get("titel") or "",
            company=p.get("arbeitgeber") or "Unknown",
            url=(
                f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{hash_id}"
                if hash_id else ""
            ),
            location=location_str,
            ref=hash_id or p.get("refnr") or "",
            posted=p.get("aktuelleVeroeffentlichungsdatum"),
        ))
    return rows


# --- Stepstone board (uses the dedicated ATS handler) ----------------------

async def _stepstone_board_list(
    _client: httpx.AsyncClient, search: Search, limit: int
) -> list[dict]:
    """Delegate to the StepStone ATS handler with the search term in the URL."""
    from backend.scraper.ats.stepstone import scrape as _ss_scrape
    term = term_of(search)
    if term:
        slug = re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")
        url = f"https://www.stepstone.de/jobs/{slug}/"
    else:
        url = "https://www.stepstone.de/jobs/"

    page_cap = max(1, (limit + 24) // 25)   # 25 jobs per Stepstone page
    rows = await _ss_scrape(url, debug=False, max_pages=page_cap)
    # _ss_scrape returns list[dict] with title/url/location/company
    out = []
    for r in rows[:limit]:
        out.append(make_row(
            title=r.get("title") or "",
            company=r.get("company") or "Unknown",
            url=r.get("url") or "",
            location=r.get("location") or "",
            ref=r.get("url") or "",
        ))
    return out


# --- Board definitions (Playwright-backed) ----------------------------------

def _pw_board(label: str, url: str, key: str) -> Board:
    """Create a Board backed by Playwright for the given URL."""
    async def _listing(
        client: httpx.AsyncClient, search: Search, limit: int
    ) -> list[dict]:
        return await _playwright_list(client, search, limit, url, key)

    return Board(label=label, listing=_listing)


GERMAN_BOARDS: dict[str, Board] = {
    "arbeitsagentur": Board(
        label="Bundesagentur für Arbeit",
        listing=_arbeitsagentur_list,
    ),
    "indeed_de": _pw_board(
        "Indeed DE",
        "https://de.indeed.com/jobs",
        "indeed_de",
    ),
    "monster": _pw_board(
        "Monster DE",
        "https://www.monster.de/jobs/suche/",
        "monster",
    ),
    "google_careers": _pw_board(
        "Google Careers",
        "https://careers.google.com/jobs/results/",
        "google_careers",
    ),
    "stepstone": Board(
        label="StepStone DE",
        listing=_stepstone_board_list,
    ),
    "jobware": _pw_board(
        "Jobware",
        "https://www.jobware.de/",
        "jobware",
    ),
    "xing": _pw_board(
        "Xing Jobs",
        "https://www.xing.com/jobs/search",
        "xing",
    ),
    "kimeta": _pw_board(
        "Kimeta",
        "https://www.kimeta.de/",
        "kimeta",
    ),
    "metajob": _pw_board(
        "MetaJob",
        "https://www.metajob.de/jobsuche",
        "metajob",
    ),
    "karrieresprung": _pw_board(
        "Karrieresprung",
        "https://www.karrieresprung.de/jobs/",
        "karrieresprung",
    ),
    "stellenanzeigen": _pw_board(
        "Stellenanzeigen.de",
        "https://www.stellenanzeigen.de/",
        "stellenanzeigen",
    ),
    "backinjob": _pw_board(
        "BackInJob",
        "https://www.backinjob.de/",
        "backinjob",
    ),
    "kalaydo": _pw_board(
        "Kalaydo",
        "https://www.kalaydo.de/",
        "kalaydo",
    ),
    "jobs_de": _pw_board(
        "Jobs.de",
        "https://www.jobs.de/",
        "jobs_de",
    ),
    "jobstairs": _pw_board(
        "JobStairs",
        "https://www.jobstairs.de/",
        "jobstairs",
    ),
    "meinestadt": _pw_board(
        "MeineStadt Jobs",
        "https://jobs.meinestadt.de/",
        "meinestadt",
    ),
    "stellenanbieter": _pw_board(
        "Stellenanbieter.de",
        "https://www.stellenanbieter.de/",
        "stellenanbieter",
    ),
    "yourfirm": _pw_board(
        "Yourfirm",
        "https://www.yourfirm.de/",
        "yourfirm",
    ),
    "aktuellejobs": _pw_board(
        "AktuelleJobs",
        "https://www.aktuellejobs.de/",
        "aktuellejobs",
    ),
    "finest_jobs": _pw_board(
        "FinestJobs",
        "https://www.finest-jobs.com/",
        "finest_jobs",
    ),
    "jobsintown": _pw_board(
        "JobsInTown",
        "https://www.jobsintown.de/",
        "jobsintown",
    ),
    "stellenmarkt_1a": _pw_board(
        "1A-Stellenmarkt",
        "https://www.1a-stellenmarkt.de/",
        "stellenmarkt_1a",
    ),
    "ibusiness": _pw_board(
        "iBusiness Jobs",
        "https://www.ibusiness.de/jobs/",
        "ibusiness",
    ),
    "ingenieurcenter": _pw_board(
        "INGENIEURCENTER",
        "https://www.ingenieurcenter.de/",
        "ingenieurcenter",
    ),
    "mapmeo": _pw_board(
        "MapMeo",
        "https://www.mapmeo.com/",
        "mapmeo",
    ),
    "chemie": _pw_board(
        "Chemie.de Jobs",
        "https://www.chemie.de/jobs/",
        "chemie",
    ),
    "bankjob": _pw_board(
        "BankJob",
        "https://www.bankjob.de/",
        "bankjob",
    ),
    "handwerkerjobs": _pw_board(
        "Handwerkerjobs",
        "https://www.handwerkerjobs.de/",
        "handwerkerjobs",
    ),
    "hotelcareer": _pw_board(
        "Hotelcareer",
        "https://www.hotelcareer.de/",
        "hotelcareer",
    ),
    "pharmajobs": _pw_board(
        "Pharmajobs",
        "https://www.pharmajobs.com/",
        "pharmajobs",
    ),
}

DEFAULT_GERMAN_BOARDS = ["arbeitsagentur", "stepstone", "xing", "kimeta"]


# --- run / preview entry points ---------------------------------------------

async def _run_board(
    board_key: str,
    board: Board,
    search: Search,
    limit: int,
    existing_refs: set,
    breakdown: dict,
) -> list[dict]:
    async with _build_client() as client:
        try:
            rows = await board.listing(client, search, limit)
        except BoardError as exc:
            logger.warning("german_boards [%s] error: %s", board_key, exc)
            breakdown[board_key] = {"error": str(exc), "found": 0, "new": 0}
            return []
        except Exception as exc:
            logger.error("german_boards [%s] unexpected error: %s", board_key, exc, exc_info=True)
            breakdown[board_key] = {"error": str(exc), "found": 0, "new": 0}
            return []

    found = len(rows)
    new_rows = [r for r in rows if r.get("ref") not in existing_refs]
    breakdown[board_key] = {
        "label": board.label,
        "found": found,
        "new": len(new_rows),
    }
    return new_rows


def _build_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(30),
        follow_redirects=True,
        headers={"User-Agent": _UA, "Accept-Language": "de-DE,de;q=0.9"},
    )


def _selected_boards(search: Search) -> dict[str, Board]:
    sources = getattr(search, "sources", None) or DEFAULT_GERMAN_BOARDS
    if not isinstance(sources, list):
        sources = DEFAULT_GERMAN_BOARDS
    selected = {k: GERMAN_BOARDS[k] for k in sources if k in GERMAN_BOARDS}
    return selected or {k: GERMAN_BOARDS[k] for k in DEFAULT_GERMAN_BOARDS if k in GERMAN_BOARDS}


async def run(search: Search) -> dict:
    """Entry point: runs all selected German boards, inserts new jobs, returns stats."""
    from backend.models.db import SessionLocal, Job, get_existing_external_ids
    from backend.scraper._shared.dedup import make_external_id, make_content_hash
    from backend.scraper._shared.posting_links import counts_as_new
    from sqlalchemy.exc import IntegrityError

    boards = _selected_boards(search)
    limit = 50

    db = SessionLocal()
    try:
        existing = get_existing_external_ids(db)
    finally:
        db.close()

    breakdown: dict = {}
    tasks = [
        _run_board(k, b, search, limit, existing, breakdown)
        for k, b in boards.items()
    ]
    results = await asyncio.gather(*tasks)
    all_rows = [r for rows in results for r in rows]

    jobs_found = sum(bd.get("found", 0) for bd in breakdown.values())
    new_jobs = 0
    errors: list[str] = []

    db = SessionLocal()
    try:
        for row in all_rows:
            ext_id = make_external_id(row["url"])
            if ext_id in existing:
                continue
            if not counts_as_new(row, db, search.account_id):
                continue
            job = Job(
                account_id=search.account_id,
                search_id=search.id,
                title=row["title"],
                company=row["company"],
                url=row["url"],
                location=row["location"],
                description=row["description"],
                salary_min=row["salary_min"],
                salary_max=row["salary_max"],
                date_posted=row["posted"],
                external_id=ext_id,
                content_hash=make_content_hash(row),
                source="german_boards",
                source_breakdown=breakdown,
                work_arrangement=row.get("arrangement"),
            )
            db.add(job)
            try:
                db.commit()
                new_jobs += 1
                existing.add(ext_id)
            except IntegrityError:
                db.rollback()
    except Exception as exc:
        errors.append(str(exc))
        logger.error("german_boards run error: %s", exc, exc_info=True)
        db.rollback()
    finally:
        db.close()

    board_errors = [
        f"{k}: {bd['error']}"
        for k, bd in breakdown.items()
        if "error" in bd
    ]
    errors.extend(board_errors)

    return {
        "jobs_found": jobs_found,
        "new_jobs": new_jobs,
        "source_breakdown": breakdown,
        "error": "; ".join(errors) if errors else None,
    }


async def preview(search: Search, db) -> dict:
    """Test run: returns found rows without saving them."""
    boards = _selected_boards(search)
    limit = 10
    breakdown: dict = {}

    tasks = [
        _run_board(k, b, search, limit, set(), breakdown)
        for k, b in boards.items()
    ]
    results = await asyncio.gather(*tasks)
    all_rows = [r for rows in results for r in rows]

    return {
        "jobs_found": sum(bd.get("found", 0) for bd in breakdown.values()),
        "new_jobs": len(all_rows),
        "source_breakdown": breakdown,
        "error": None,
    }
