"""Employer Form of a vacancy and trusted sources (AC-11, AC-13, AC-19, AC-35-37).

A vacancy of a career page or of an import has its own form. For a job board vacancy the Job
Seeker pastes the link and the employer name. Unattended Mode takes only a career page of a
company that the Job Seeker confirmed. A confirmation holds the SHA-256 of the content, so a
change cancels it.

The account scoping of the ORM selects the rows, so a row of another account looks absent.
The functions flush and do not commit: the caller owns the transaction.
Do not log companies, titles, links or CV text here.
"""
import asyncio
import hashlib
import json
import re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from uuid import UUID

import httpx

from backend.apply.domain.companies import company_key
from backend.apply.repo_settings import _lock_account
from backend.models.db import Company, Resume, utcnow
from backend.scraper._shared.link_kinds import BOARD_HOSTS, _on_board, job_link
from backend.scraper._shared.url_safety import (
    MAX_REDIRECTS, ResolvedURL, resolve_public_http_url,
)

_TIMEOUT_SECONDS = 15.0
_IMPORT_SOURCES = frozenset({"manual", "extension"})
_CAREER_SOURCE = "direct"   # company_pages.py

# A real description has sentences, and most of its words are in long lines. A menu has not.
_MIN_PROSE_WORDS = 40
_MIN_LINE_WORDS = 5
_MIN_SENTENCES = 2


class FormUrlNotAllowed(ValueError):
    """The link must not be used as an Employer Form."""


class FormSiteUnavailable(FormUrlNotAllowed):
    """The site does not answer now. The link can be correct, so try again later."""


class ContentChanged(ValueError):
    """The content is not what the Job Seeker saw."""


@dataclass(frozen=True)
class EmployerForm:
    form_url: str | None
    form_source: str | None   # career_page, pasted, import; None: no form (AC-11)
    company_id: UUID | None
    company: str | None


@dataclass(frozen=True)
class SourceCheck:
    company: str | None   # None: unknown employer (AC-19)
    trusted: bool         # AC-36


# ── Employer Form ────────────────────────────────────────────────────────────

async def _checked_target(url: str) -> ResolvedURL:
    """The pinned address of an http(s) link that is public and not on a job board."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in ("http", "https") or "@" in parsed.netloc:
            raise FormUrlNotAllowed("The link must be http or https, without user info")
        if _on_board(url):
            raise FormUrlNotAllowed("The link is on a job board")
        target = await asyncio.to_thread(resolve_public_http_url, url)
    except FormUrlNotAllowed:
        raise
    except ValueError as error:   # the address check refused it, or the link is malformed
        if isinstance(error.__cause__, socket.gaierror):
            raise FormSiteUnavailable("The name of the site has no address now") from None
        raise FormUrlNotAllowed("The link is not a public web address") from None
    if _on_board("https://" + target.host_header):   # the name as DNS reads it
        raise FormUrlNotAllowed("The link is on a job board")
    return target


async def _redirect_of(client: httpx.AsyncClient, target: ResolvedURL) -> str | None:
    """The Location of one request to the pinned address. The body is not read."""
    scheme = "https://" if target.tls else "http://"
    for ip in target.ips:
        try:
            async with client.stream(
                    "GET", scheme + target.authority(ip) + target.path_and_query,
                    headers={"Host": target.host_header},
                    extensions={"sni_hostname": target.sni_hostname}) as response:
                return response.headers.get("location") if response.is_redirect else None
        except (httpx.ConnectError, httpx.ConnectTimeout):
            continue   # try the next address
        except (httpx.HTTPError, httpx.InvalidURL):
            break
    raise FormSiteUnavailable("The site of the link does not answer")


async def check_form_url(url: str) -> str:
    """The pasted link, if it and each redirect pass (AC-37).

    safe_get has no check for each redirect, and a job board must get no request.
    """
    link = (url or "").strip()
    hop = link
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            location = await _redirect_of(client, await _checked_target(hop))
            if not location:
                return link
            try:
                hop = urljoin(hop, location)
            except ValueError:
                raise FormUrlNotAllowed("The link has a malformed redirect") from None
    raise FormUrlNotAllowed("The link has too many redirects")


async def _own_form(job) -> tuple:
    """(form_url, form_source) from the links of the vacancy, without a request."""
    if job.source == _CAREER_SOURCE:
        # Not `apply_url`: a duplicate from an import can write its link there (mark_duplicate)
        link, form_source = job.url, "career_page"
    elif job.source in _IMPORT_SOURCES:
        link, form_source = job_link(job), "import"
    else:
        return None, None
    try:
        await _checked_target(link or "")
    except FormSiteUnavailable:
        raise
    except FormUrlNotAllowed:
        return None, None
    return link, form_source


async def employer_form(db, job, *, form_url=None, company=None) -> EmployerForm:
    """`form_url` and `company` are what the Job Seeker pasted. FormUrlNotAllowed: bad link.

    FormSiteUnavailable: a technical failure, not a vacancy without a form.
    """
    if form_url is not None:
        return EmployerForm(await check_form_url(form_url), "pasted", None, company)
    url, form_source = await _own_form(job)
    row = db.query(Company).filter(Company.name == job.company).first() if url else None
    return EmployerForm(url, form_source, row.id if row else None, job.company)


# ── Trusted source ───────────────────────────────────────────────────────────

def _squash(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


_NOT_EMPLOYERS = frozenset({
    "unknown", "confidential", "anonym", "vertraulich", "na", "none", "notspecified",
    "notavailable", "keineangabe", "unbekannt"} | {
    _squash(name) for host in BOARD_HOSTS for name in (host, host.split(".")[0])})
_RECRUITERS = re.compile(
    r"^(?:hays|randstad|michael page|robert half|adecco|manpower|manpowergroup|gulp|brunel|ferchau"
    r"|page personnel|akkodis|experis|amadeus fire|dis ag|tempton|persona service|jobimpulse"
    r"|computer futures|progressive|sthree|kelly services|etengo|solcom)\b"
    r"|personalberatung|personaldienstleist|personalvermittlung|recruiting|recruitment"
    r"|zeitarbeit|headhunt|staffing")
_CONSENT_LINE = re.compile(
    r"cookie|datenschutz|privacy|einwilligung|consent|akzeptier|accept all|website zu", re.IGNORECASE)
# A vacancy names at least two of these: the tasks, the profile, the offer.
_VACANCY_PARTS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\b(?:tasks?|responsib\w+|duties|your role|the role|what you.ll do|you will|aufgaben?\w*"
    r"|taetigkeit\w*|tätigkeit\w*|verantwort\w+|deine rolle|ihre rolle|das erwartet)\b",
    r"\b(?:requirements?|qualifications?|your profile|you have|you bring|skills|experience"
    r"|anforderung\w*|profil|qualifikation\w*|erfahrung\w*|kenntnisse|mitbring\w*|bringst"
    r"|voraussetzung\w*|ausbildung|studium)\b",
    r"\b(?:we offer|benefits|our offer|wir bieten|unser angebot|vacation|urlaub\w*|vollzeit"
    r"|teilzeit|full[- ]time|part[- ]time|unbefristet\w*|homeoffice|\(m/w/d\))"))


def _is_employer(name: str | None) -> bool:
    """False for no name, a job board or a recruiter."""
    key = company_key(name)
    return bool(key) and _squash(key) not in _NOT_EMPLOYERS and not _RECRUITERS.search(key)


def _is_real_description(text: str | None) -> bool:
    kept = [line for line in (text or "").splitlines() if not _CONSENT_LINE.search(line)]
    plain = "\n".join(kept)
    if sum(bool(part.search(plain)) for part in _VACANCY_PARTS) < 2:
        return False
    lines = [len(re.findall(r"\w+", line)) for line in kept]
    prose = sum(words for words in lines if words >= _MIN_LINE_WORDS)
    sentences = len(re.findall(r"[.!?](?=\s|$)", plain))
    return (prose >= _MIN_PROSE_WORDS and prose * 2 >= sum(lines)
            and sentences >= _MIN_SENTENCES)


def check_source(db, job, form: EmployerForm) -> SourceCheck:
    """The `company` and `source_trusted` values of UnattendedCheck."""
    company = form.company if _is_employer(form.company) else None
    row = None
    if company and form.form_source == "career_page" and form.company_id:
        row = db.query(Company).filter(Company.id == form.company_id).first()
    trusted = (row is not None and is_company_confirmed(row)
               and _is_real_description(job.description))
    return SourceCheck(company, trusted)


# ── Confirmations ────────────────────────────────────────────────────────────

def _content_hash(content) -> str:
    """SHA-256 of one canonical JSON form: sorted keys, no spaces."""
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def cv_hash(resume) -> str:
    return _content_hash(resume.json_data)


def company_hash(company) -> str:
    return _content_hash({"name": company.name, "scrape_urls": company.scrape_urls or []})


def _locked(query):
    """The current row, which no other request can change before the end of the transaction."""
    return query.with_for_update().populate_existing().first()


def confirm_master_cv(db, resume_id, content_hash: str):
    """Make the base CV the one Master CV (AC-35). None: no such base CV."""
    _lock_account(db)
    row = _locked(db.query(Resume).filter(Resume.id == resume_id, Resume.is_base.is_(True)))
    if row is None:
        return None
    if cv_hash(row) != content_hash:
        raise ContentChanged("The CV changed")
    for other in db.query(Resume).filter(Resume.master_confirmed_hash.isnot(None)):
        other.master_confirmed_hash = other.master_confirmed_at = None
    row.master_confirmed_hash, row.master_confirmed_at = content_hash, utcnow()
    db.flush()
    return row


def master_cv(db):
    """The confirmed base CV with unchanged content, or None."""
    rows = db.query(Resume).filter(Resume.is_base.is_(True),
                                   Resume.master_confirmed_hash.isnot(None))
    return next((row for row in rows if row.master_confirmed_hash == cv_hash(row)), None)


def is_company_confirmed(company) -> bool:
    return company.apply_confirmed_hash == company_hash(company)


def confirm_company(db, company_id, content_hash: str):
    """Confirm the name and the links of a company (AC-36). None: no such company."""
    row = _locked(db.query(Company).filter(Company.id == company_id))
    if row is None:
        return None
    if company_hash(row) != content_hash:
        raise ContentChanged("The company changed")
    row.apply_confirmed_hash, row.apply_confirmed_at = content_hash, utcnow()
    db.flush()
    return row
