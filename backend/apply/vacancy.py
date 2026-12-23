"""The vacancy text of an Employer Form, for the preparation and the worker (AC-05, AC-06).

The two use this one function, thus `normalize_text` of an unchanged page gives an equal text.
The text of the page is untrusted data. Do not log it or the link here.
"""
import html
import json

from backend.apply.domain.text import normalize_text
from backend.scraper._shared import still_open
from backend.scraper._shared.html_text import html_to_text
from backend.scraper._shared.postings import posting_key


async def read_vacancy(form_url: str) -> tuple[str, str | None]:
    """("open", text), ("closed", None) or ("unknown", None). Never "open" without a text.

    The state and the text come from one reply: a second request can get a bot check.
    """
    replies = []

    async def fetch(url):
        got = await still_open._fetch_whole(url)
        replies.append((url, got))
        return got

    state, _reason = await still_open.check_link(form_url, fetch=fetch)
    if state != still_open.OPEN:
        return state, None
    text = _text_of(form_url, *replies[-1])
    if not normalize_text(text):
        return still_open.UNKNOWN, None
    return still_open.OPEN, text


def _text_of(form_url: str, asked_url: str, got) -> str:
    """The visible text of the vacancy, or "" if it cannot be read.

    Greenhouse comes from its job API only: the text of its page is a different text.
    """
    if got is None or got[0] != 200:
        return ""
    is_greenhouse = (posting_key(form_url) or "").startswith("greenhouse:")
    api = still_open._greenhouse_api(form_url) if is_greenhouse else None
    if api is None:
        return _visible(got[2])
    return _job_text(got[2]) if asked_url == api else ""


def _visible(page: str) -> str:
    return html_to_text(still_open._HIDDEN.sub(" ", page or ""))


def _job_text(body: str) -> str:
    """Title, location and description of a Greenhouse job. The API gives the description as escaped HTML."""
    try:
        job = json.loads(body)
        content = html.unescape(job["content"])
        location = (job.get("location") or {}).get("name") or ""
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""
    if not content.strip():
        return ""
    return "\n".join([job.get("title") or "", location, _visible(content)])
