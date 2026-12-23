"""Immutable copies of an Application: PDF, SHA-256 and deletion (ADR-0003, AC-31).

A copy is inserted or deleted, never updated.
Transaction rules of the data access in this package:
- repo.py: each function commits.
- repo_settings.py: each function flushes, and the caller commits.
- this module: create_snapshot and delete_copies commit.
Logs have ids only.
"""
import hashlib
import json
import logging

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.apply import repo
from backend.models.db import (
    ApplicationPackage,
    CoverLetter,
    PackageSnapshot,
    Resume,
    Submission,
    TracerLink,
    utcnow,
)

logger = logging.getLogger("jobnavigator.apply.snapshots")

_CONTENT_COLUMNS = ("cv_pdf", "cover_letter_pdf", "answers", "consents", "facts", "job_text",
                    "form_text", "form_url")
_SAVE_ATTEMPTS = 3   # SQLite has no row lock: two callers can try the same version


# ── Hash ─────────────────────────────────────────────────────────────────────

def snapshot_hash(*, cv_pdf, cover_letter_pdf, answers, consents, facts, job_text, form_text,
                  form_url) -> str:
    """SHA-256 of the canonical JSON of the content: sorted keys, each PDF by its digest."""
    content = dict(
        cv_pdf=_digest(cv_pdf), cover_letter_pdf=_digest(cover_letter_pdf), answers=answers,
        consents=consents, facts=facts, job_text=job_text, form_text=form_text,
        form_url=form_url)
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _digest(data: bytes | None) -> str | None:
    return None if data is None else hashlib.sha256(data).hexdigest()


def verify_snapshot(snapshot) -> bool:
    """True if the content of the copy agrees with its stored hash."""
    content = {name: getattr(snapshot, name) for name in _CONTENT_COLUMNS}
    return snapshot.sha256 == snapshot_hash(**content)


# ── PDF ──────────────────────────────────────────────────────────────────────

async def _abort_request(route):
    await route.abort()


async def _render_offline(html: str, **pdf_options) -> bytes:
    """As `_render_pdf` of routes_resumes, but with no network, also not for Google Fonts."""
    from backend.api import routes_resumes

    browser = await routes_resumes._get_browser()
    context = await browser.new_context(java_script_enabled=False)
    try:
        await context.route("**/*", _abort_request)
        page = await context.new_page()
        await page.set_content(html, wait_until="networkidle")
        return await page.pdf(**pdf_options)
    finally:
        await context.close()


def _pdf_options(page_format, **extra) -> dict:
    paper = "A4" if (page_format or "letter").lower() == "a4" else "Letter"
    return dict(format=paper, print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, **extra)


def _cv_page(db, resume_id) -> tuple[str, dict]:
    """(HTML, PDF options) of the CV. The links stay as the CV has them: no tracer link."""
    from backend.api import routes_resumes

    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if resume is None:
        raise repo._reject(db, repo.InvalidState("The package has no CV"))
    footer = routes_resumes._resume_footer_text(db, resume)
    html = routes_resumes._render_html(
        resume.json_data or {}, resume.template, resume.page_format or "letter")
    return html, _pdf_options(
        resume.page_format, display_header_footer=bool(footer), header_template="<span></span>",
        footer_template=routes_resumes._footer_html_template(footer))


def _letter_page(db, cover_letter_id) -> tuple[str, dict]:
    from backend.api import routes_cover_letters

    letter = db.query(CoverLetter).filter(CoverLetter.id == cover_letter_id).first()
    if letter is None:
        raise repo._reject(db, repo.InvalidState("The Cover Letter does not exist"))
    html = routes_cover_letters._render_html(
        letter.json_data or {}, letter.template, letter.page_format or "letter")
    return html, _pdf_options(letter.page_format)


# ── Create a copy ────────────────────────────────────────────────────────────

def _inputs(package: ApplicationPackage) -> dict:
    """The fields of the package that a copy comes from. A deletion also changes them."""
    names = ("resume_id", "cover_letter_id", "form_url", "answers", "consents", "facts",
             "copies_purged_at")
    return {name: getattr(package, name) for name in names}


def _pages(db, inputs: dict) -> tuple:
    """(CV page, Cover Letter page or None) of the documents of `_inputs`."""
    letter_id = inputs["cover_letter_id"]
    return _cv_page(db, inputs["resume_id"]), _letter_page(db, letter_id) if letter_id else None


async def _render_pages(pages: tuple, render=None) -> tuple:
    """(PDF of the CV, PDF of the Cover Letter or None)."""
    render = render or _render_offline
    cv_page, letter_page = pages
    return (await render(cv_page[0], **cv_page[1]),
            await render(letter_page[0], **letter_page[1]) if letter_page else None)


def _content(inputs: dict, pdfs: tuple, *, job_text, form_text) -> dict:
    """The content columns of a copy."""
    names = ("answers", "consents", "facts", "form_url")
    return dict(cv_pdf=pdfs[0], cover_letter_pdf=pdfs[1], job_text=job_text,
                form_text=form_text, **{name: inputs[name] for name in names})


async def create_snapshot(db, package_id, *, job_text, form_text,
                          render=None) -> PackageSnapshot:
    """Make the PDF files one time and save the next version of the copy."""
    inputs = _inputs(repo._require(db, ApplicationPackage, package_id))
    pages = _pages(db, inputs)
    db.commit()   # no open transaction during the render
    pdfs = await _render_pages(pages, render)
    content = _content(inputs, pdfs, job_text=job_text, form_text=form_text)
    for _ in range(_SAVE_ATTEMPTS):
        newest = _newest_version(db, package_id)
        try:
            return _save_copy(db, package_id, inputs, content)
        except IntegrityError:
            db.rollback()
            if _newest_version(db, package_id) == newest:   # not a version of another caller
                raise
    raise repo.InvalidState("Other copies of this package are in progress")


def _newest_version(db, package_id) -> int:
    return db.query(func.max(PackageSnapshot.version)).filter(
        PackageSnapshot.package_id == package_id).scalar() or 0


def _save_copy(db, package_id, inputs, content) -> PackageSnapshot:
    """Insert the next version and delete the older copies that have no Submission."""
    package = repo._require(db, ApplicationPackage, package_id, lock=True)
    if _inputs(package) != inputs:
        raise repo._reject(db, repo.InvalidState("The package changed during the render"))
    version = _newest_version(db, package_id) + 1
    sent = db.query(Submission.snapshot_id).filter(
        Submission.package_id == package_id, Submission.snapshot_id.isnot(None))
    db.query(PackageSnapshot).filter(
        PackageSnapshot.package_id == package_id, PackageSnapshot.version < version,
        PackageSnapshot.id.notin_(sent.scalar_subquery()),
    ).delete(synchronize_session=False)
    snapshot = PackageSnapshot(
        package_id=package_id, version=version, sha256=snapshot_hash(**content), **content)
    db.add(snapshot)
    db.commit()
    logger.info("package %s has copy version %s", package_id, version)
    return snapshot


# ── Delete the copies (AC-31) ────────────────────────────────────────────────

def delete_copies(db, package_id, *, now=None) -> ApplicationPackage:
    """Delete all copies and the documents of the package in one transaction.

    The company, the title, the dates, the method and the result stay.
    """
    # Submissions before the package: the same order of the locks as for a Submission result
    db.query(Submission.id).filter(Submission.package_id == package_id).order_by(
        Submission.id).with_for_update(key_share=True).all()
    package = repo._require(db, ApplicationPackage, package_id, lock=True)
    live = db.query(Submission.id).filter(
        Submission.package_id == package_id,
        Submission.status.in_(repo._UNFINISHED_STATUSES)).first()
    if live:
        raise repo._reject(db, repo.InvalidState("A Submission of this package is not finished"))
    try:
        copies = db.query(PackageSnapshot).filter(
            PackageSnapshot.package_id == package_id).delete(synchronize_session=False)
        documents = _delete_documents(db, package)
        content = _erase_content(db, package)
        if copies or documents or content or package.copies_purged_at is None:
            package.copies_purged_at = now or utcnow()
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info("package %s: copies deleted", package_id)
    return package


def _used_elsewhere(db, package, column, document_id) -> bool:
    return db.query(ApplicationPackage.id).filter(
        column == document_id, ApplicationPackage.id != package.id).first() is not None


def _delete_documents(db, package) -> bool:
    """The Tailored CV and the Cover Letter of this package only. The Master CV stays."""
    from backend.api import routes_resumes

    before = (package.cover_letter_id, package.resume_id)
    letter = db.query(CoverLetter).filter(CoverLetter.id == package.cover_letter_id).first()
    if (letter and letter.job_id == package.job_id and not _used_elsewhere(
            db, package, ApplicationPackage.cover_letter_id, letter.id)):
        _release_tracer_links(db, "cover_letter_id", letter.id)
        db.delete(letter)
        package.cover_letter_id = None
    resume = db.query(Resume).filter(Resume.id == package.resume_id).first()
    if (resume and not resume.is_base and resume.job_id == package.job_id
            and not _used_elsewhere(db, package, ApplicationPackage.resume_id, resume.id)):
        _release_tracer_links(db, "resume_id", resume.id)
        db.delete(resume)
        package.resume_id = None
        db.flush()
        if package.job_id:   # as in the route that deletes a CV
            routes_resumes._clear_orphan_tailored_score(db, package.job_id)
    return (package.cover_letter_id, package.resume_id) != before


def _release_tracer_links(db, column: str, document_id) -> None:
    """A link that the other document also uses stays for that document."""
    for link in db.query(TracerLink).filter(getattr(TracerLink, column) == document_id).all():
        setattr(link, column, None)
        if link.resume_id is None and link.cover_letter_id is None:
            db.delete(link)
    db.flush()


def _erase_content(db, package) -> bool:
    """True if the package had content."""
    had_content = any((package.form_url, package.form_structure, package.answers,
                       package.consents, package.facts, package.open_items))
    package.form_url = None
    package.form_structure = None
    package.reason_detail = None
    package.answers, package.consents, package.facts, package.open_items = [], [], [], []
    for submission in db.query(Submission).filter(Submission.package_id == package.id).all():
        submission.snapshot_id = None
        submission.snapshot_sha256 = None
        submission.reason_detail = None
        submission.confirmation_text = None
    return had_content
