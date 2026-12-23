"""Immutable copies of an Application (T8, ADR-0003, AC-03, AC-05, AC-20, AC-31).

The contract of backend/apply/snapshots.py that these tests use:

  await create_snapshot(db, package_id, *, job_text, form_text, render=None) -> PackageSnapshot
      Documents from `resume_id` and `cover_letter_id` of the package. Answers, consents, facts
      and form_url from its draft. `render(html, **pdf_options) -> bytes` is async; None is the
      real renderer.
  snapshot_hash(*, <each content column>) -> str
  verify_snapshot(snapshot) -> bool
  delete_copies(db, package_id, *, now=None) -> ApplicationPackage

create_snapshot and delete_copies commit. They raise NotFound and InvalidState of
backend/apply/repo.py.

The race tests use two threads. The PostgreSQL ones run when TEST_PG_URL is set.
"""
import asyncio
import importlib
import logging
import re
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import event, inspect
from sqlalchemy.exc import IntegrityError

from backend.accounts import context as mt
from backend.tests.apply_fixtures import (
    make_job,
    make_package,
    make_snapshot,
    make_submission,
)
from backend.tests.test_apply_models_settings import pg_schema  # noqa: F401 (fixture)
from backend.tests.test_apply_repo import _race, shared_db  # noqa: F401 (fixture)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
JOB_TEXT = "backend developer berlin"
FORM_TEXT = "first name work permit"
FORM_URL = "https://jobs.example.test/apply/1"
CONTACT_URL = "https://github.com/example-seeker"
TRACER_HOST = "track.example.test"

ANSWERS = [{"question_id": "q1", "text": "Work permit?", "value": "Ja",
            "source": "verified_answer",
            "verified_answer_id": "00000000-0000-4000-8000-000000000050"}]
CONSENTS = [{"consent_id": "c1", "text": "Test consent", "required": True, "accepted": True}]
FACTS = [{"fact_id": "f1", "text": "Test fact", "document": "cv", "source": "master_cv",
          "source_ref": "work[0]"}]


def _snapshots():
    return importlib.import_module("backend.apply.snapshots")


def _repo():
    return importlib.import_module("backend.apply.repo")


def _models():
    return importlib.import_module("backend.models.db")


def _content_columns():
    """Each column of the copy that is content. A new column is content until this says no."""
    not_content = {"id", "account_id", "package_id", "version", "sha256", "created_at"}
    return {c.name for c in _models().PackageSnapshot.__table__.columns} - not_content


class FakeRenderer:
    """Stands for Chromium: records each call and gives other bytes for each document."""

    def __init__(self, during=None):
        self.calls = []
        self.during = during

    async def __call__(self, html, **options):
        self.calls.append((html, options))
        if self.during:
            self.during()
        kind = "letter" if "LETTERMARKER" in html else "cv"
        return f"%PDF-1.4 {kind} {len(self.calls)}".encode()


def _save(db, row):
    db.add(row)
    db.commit()
    return row


def _resume(db, job, *, is_base=False, **kw):
    values = dict(
        name="CV", is_base=is_base, job_id=job.id if job else None, template="inter",
        page_format="a4",
        json_data={"header": {"name": "Erika Muster", "contact_items": [
            {"text": "GitHub", "url": CONTACT_URL}]}, "summary": "CVMARKER summary"})
    return _save(db, _models().Resume(**{**values, **kw}))


def _letter(db, job, resume=None, **kw):
    values = dict(
        name="Letter", job_id=job.id if job else None, resume_id=resume.id if resume else None,
        template="inter", page_format="a4",
        json_data={"header": {"name": "Erika Muster", "contact_items": [
            {"text": "GitHub", "url": CONTACT_URL}]}, "body_paragraphs": ["LETTERMARKER body"]})
    return _save(db, _models().CoverLetter(**{**values, **kw}))


def _prepared(db, *, letter=True, **kw):
    """A package with its Master CV, Tailored CV, Cover Letter and draft."""
    job = make_job(db)
    master = _resume(db, None, is_base=True, name="Master CV")
    tailored = _resume(db, job, parent_id=master.id)
    cover = _letter(db, job, tailored) if letter else None
    values = dict(resume_id=tailored.id, cover_letter_id=cover.id if cover else None,
                  form_url=FORM_URL, answers=ANSWERS, consents=CONSENTS, facts=FACTS)
    package = make_package(db, job, **{**values, **kw})
    return SimpleNamespace(job=job, master=master, tailored=tailored, letter=cover,
                           package=package)


async def _create(db, package_id, render=None, **kw):
    values = dict(job_text=JOB_TEXT, form_text=FORM_TEXT)
    return await _snapshots().create_snapshot(
        db, package_id, render=render or FakeRenderer(), **{**values, **kw})


def _rows(model_name, **filters):
    """The rows as a new session reads them."""
    m = _models()
    with m.SessionLocal() as session:
        model = getattr(m, model_name)
        rows = session.query(model).filter_by(**filters).all()
        for row in rows:
            for column in model.__table__.columns:
                getattr(row, column.key)   # load the deferred columns
        return rows


def _exists(model_name, row):
    """`row` is an id or a row. A deleted row cannot load its id again, thus use its identity."""
    row_id = inspect(row).identity[0] if hasattr(row, "_sa_instance_state") else row
    return bool(_rows(model_name, id=row_id))


def _content(row):
    return {name: getattr(row, name) for name in _content_columns()}


@contextmanager
def _statements(engine):
    seen = []

    def record(conn, cursor, statement, *args):
        seen.append(" ".join(statement.split()))

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


# ── Create a copy (AC-03, AC-20) ─────────────────────────────────────────────

async def test_copy_keeps_documents_draft_and_texts(test_db):
    data = _prepared(test_db)
    render = FakeRenderer()

    created = await _create(test_db, data.package.id, render)

    [copy] = _rows("PackageSnapshot", package_id=data.package.id)
    assert copy.id == created.id
    assert copy.version == 1
    assert copy.cv_pdf.startswith(b"%PDF-1.4 cv")
    assert copy.cover_letter_pdf.startswith(b"%PDF-1.4 letter")
    assert (copy.answers, copy.consents, copy.facts) == (ANSWERS, CONSENTS, FACTS)
    assert (copy.job_text, copy.form_text, copy.form_url) == (JOB_TEXT, FORM_TEXT, FORM_URL)
    assert len(render.calls) == 2, "one render for each document"
    assert [options.get("format") for _, options in render.calls] == ["A4", "A4"]


async def test_copy_has_the_sha256_of_its_stored_content(test_db):
    data = _prepared(test_db)

    await _create(test_db, data.package.id)

    [copy] = _rows("PackageSnapshot", package_id=data.package.id)
    assert re.fullmatch(r"[0-9a-f]{64}", copy.sha256)
    assert copy.sha256 == _snapshots().snapshot_hash(**_content(copy))
    assert _snapshots().verify_snapshot(copy) is True


async def test_copy_without_a_cover_letter_has_no_letter_pdf(test_db):
    data = _prepared(test_db, letter=False)
    render = FakeRenderer()

    await _create(test_db, data.package.id, render)

    [copy] = _rows("PackageSnapshot", package_id=data.package.id)
    assert copy.cover_letter_pdf is None
    assert len(render.calls) == 1
    assert _snapshots().verify_snapshot(copy) is True


async def test_later_changes_of_the_sources_do_not_change_the_copy(test_db):
    data = _prepared(test_db)
    render = FakeRenderer()
    await _create(test_db, data.package.id, render)
    [before] = _rows("PackageSnapshot", package_id=data.package.id)

    changed = {"header": {"name": "Changed"}, "summary": "changed"}
    data.master.json_data = changed
    data.tailored.json_data = changed
    data.letter.json_data = changed
    data.package.answers = []
    data.package.form_url = "https://jobs.example.test/apply/2"
    test_db.commit()

    [after] = _rows("PackageSnapshot", package_id=data.package.id)
    assert (_content(after), after.sha256) == (_content(before), before.sha256)
    assert _snapshots().verify_snapshot(after) is True
    assert len(render.calls) == 2, "the PDF is made one time"


async def test_package_without_a_cv_gets_no_copy(test_db):
    data = _prepared(test_db, resume_id=None)

    with pytest.raises(_repo().InvalidState):
        await _create(test_db, data.package.id)

    assert _rows("PackageSnapshot") == []


async def test_another_account_cannot_make_or_delete_copies(test_db):
    data = _prepared(test_db)
    await _create(test_db, data.package.id)
    m = _models()
    other = _save(test_db, m.Account(name="Other", role="member", color=m.ACCOUNT_COLORS[1]))
    package_id = data.package.id

    with mt.use_account(other.id), m.SessionLocal() as session:
        with pytest.raises(_repo().NotFound):
            await _create(session, package_id)
        with pytest.raises(_repo().NotFound):
            _snapshots().delete_copies(session, package_id)

    assert len(_rows("PackageSnapshot", package_id=package_id)) == 1
    assert _exists("Resume", data.tailored)


# ── The hash and the check ───────────────────────────────────────────────────

_BASE = dict(cv_pdf=b"%PDF cv", cover_letter_pdf=b"%PDF letter", answers=ANSWERS,
             consents=CONSENTS, facts=FACTS, job_text=JOB_TEXT, form_text=FORM_TEXT,
             form_url=FORM_URL)
_CHANGED = dict(
    cv_pdf=b"%PDF cv.", cover_letter_pdf=b"%PDF letter.",
    answers=[{**ANSWERS[0], "value": "Nein"}],
    consents=[{**CONSENTS[0], "accepted": False}],
    facts=[{**FACTS[0], "text": "Other fact"}],
    job_text=JOB_TEXT + " x", form_text=FORM_TEXT + " x", form_url=FORM_URL + "2")


def test_the_hash_cases_cover_each_content_column():
    assert set(_BASE) == set(_CHANGED) == _content_columns()


@pytest.mark.parametrize("column", sorted(_CHANGED))
def test_a_change_of_one_content_column_changes_the_hash(column):
    snapshot_hash = _snapshots().snapshot_hash

    assert snapshot_hash(**{**_BASE, column: _CHANGED[column]}) != snapshot_hash(**_BASE)


@pytest.mark.parametrize("column", sorted(_CHANGED))
def test_a_copy_with_a_changed_column_fails_the_check(column):
    snapshots = _snapshots()
    stored = snapshots.snapshot_hash(**_BASE)

    assert snapshots.verify_snapshot(SimpleNamespace(**_BASE, sha256=stored)) is True
    altered = SimpleNamespace(**{**_BASE, column: _CHANGED[column]}, sha256=stored)
    assert snapshots.verify_snapshot(altered) is False


def test_the_hash_does_not_depend_on_the_order_of_keys():
    snapshot_hash = _snapshots().snapshot_hash
    reordered = [dict(reversed(list(item.items()))) for item in ANSWERS]

    assert snapshot_hash(**{**_BASE, "answers": reordered}) == snapshot_hash(**_BASE)


@pytest.mark.parametrize("first, second", [
    (dict(job_text="ab", form_text="c"), dict(job_text="a", form_text="bc")),
    (dict(form_text=None), dict(form_text="")),
    (dict(form_url=None), dict(form_url="None")),
    (dict(cover_letter_pdf=None), dict(cover_letter_pdf=b"")),
    (dict(cv_pdf=b"one", cover_letter_pdf=b"two"), dict(cv_pdf=b"two", cover_letter_pdf=b"one")),
    (dict(answers=FACTS, facts=ANSWERS), dict(answers=ANSWERS, facts=FACTS)),
], ids=["text-boundary", "null-or-empty", "null-or-word", "no-letter-or-empty",
        "swapped-pdfs", "swapped-lists"])
def test_two_different_contents_do_not_have_one_hash(first, second):
    snapshot_hash = _snapshots().snapshot_hash

    assert snapshot_hash(**{**_BASE, **first}) != snapshot_hash(**{**_BASE, **second})


# ── Versions, and no UPDATE ──────────────────────────────────────────────────

async def test_new_version_removes_older_copies_without_a_submission(test_db):
    data = _prepared(test_db)
    first = await _create(test_db, data.package.id)
    first_id = first.id

    second = await _create(test_db, data.package.id)

    assert second.version == 2
    assert not _exists("PackageSnapshot", first_id)


async def test_new_version_keeps_a_copy_that_has_a_submission(test_db):
    data = _prepared(test_db)
    first = await _create(test_db, data.package.id)
    make_submission(test_db, data.package, first, status="cancelled")
    await _create(test_db, data.package.id)

    await _create(test_db, data.package.id)

    versions = sorted(r.version for r in _rows("PackageSnapshot", package_id=data.package.id))
    assert versions == [1, 3]


async def test_no_operation_updates_a_copy(test_db):
    data = _prepared(test_db)
    engine = _models().engine
    with _statements(engine) as seen:
        first = await _create(test_db, data.package.id)
        make_submission(test_db, data.package, first, status="failed")
        second = await _create(test_db, data.package.id)
        _snapshots().verify_snapshot(second)
        _snapshots().delete_copies(test_db, data.package.id)

    assert [s for s in seen if s.startswith("INSERT INTO package_snapshots")]
    assert [s for s in seen if s.startswith("UPDATE package_snapshots")] == []


# ── PDF: no tracer link, no external request ─────────────────────────────────

def _enable_tracers(db):
    from backend.accounts.settings import set_setting
    set_setting(db, "tracer_links_enabled", "true")
    set_setting(db, "tracer_links_base_url", f"https://{TRACER_HOST}")
    db.commit()


async def test_pdf_has_no_tracer_link(test_db):
    data = _prepared(test_db)
    data.tailored.json_data = {**data.tailored.json_data, "footer_enabled": True}
    test_db.commit()
    _enable_tracers(test_db)
    render = FakeRenderer()

    await _create(test_db, data.package.id, render)

    for html, options in render.calls:
        assert CONTACT_URL in html
        assert TRACER_HOST not in html + str(options.get("footer_template", ""))
        assert TRACER_HOST not in str(options.get("header_template", ""))
    assert _rows("TracerLink") == []


_LOADED_URL = re.compile(
    r"""(?:@import\s+(?:url\()?|url\(|\ssrc=|<link\b[^>]*?\shref=)\s*['"]?(https?://[^'")\s>]+)""")


class _FakeBrowser:
    """A browser that loads each URL of the HTML through the route guard of the renderer."""

    def __init__(self):
        self.pages, self.loaded, self.sent = 0, [], []
        self.guard = None

    async def new_context(self, **kw):
        return _FakeContext(self)


class _FakeContext:
    def __init__(self, browser):
        self.browser = browser

    async def route(self, pattern, handler):
        self.browser.guard = handler

    async def new_page(self):
        self.browser.pages += 1
        return _FakePage(self.browser)

    async def close(self):
        pass


class _FakePage(_FakeContext):
    async def set_content(self, html, **kw):
        for url in _LOADED_URL.findall(html):
            self.browser.loaded.append(url)
            route = _FakeRoute(self.browser, url)
            if self.browser.guard:
                await self.browser.guard(route)
            else:
                await route.continue_()

    async def pdf(self, **kw):
        return b"%PDF-1.4 fake browser"


class _FakeRoute:
    def __init__(self, browser, url):
        self.browser = browser
        self.request = SimpleNamespace(url=url)

    async def continue_(self, **kw):
        self.browser.sent.append(self.request.url)

    async def abort(self, *args, **kw):
        pass


async def test_real_renderer_sends_no_request_to_an_external_host(test_db, monkeypatch):
    """Each template imports Google Fonts. The export routes allow it; a copy must not."""
    data = _prepared(test_db)
    browser = _FakeBrowser()

    async def get_browser():
        return browser

    monkeypatch.setattr("backend.api.routes_resumes._get_browser", get_browser)

    await _snapshots().create_snapshot(
        test_db, data.package.id, job_text=JOB_TEXT, form_text=FORM_TEXT)

    assert browser.pages >= 1, "the renderer of routes_resumes did not run"
    assert browser.sent == []


@pytest.mark.chromium
async def test_chromium_makes_the_pdf_without_network_and_tracers(test_db, monkeypatch):
    api = pytest.importorskip("playwright.async_api", reason="Playwright is not installed")
    data = _prepared(test_db)
    _enable_tracers(test_db)
    async with api.async_playwright() as pw:
        try:   # no name resolves, thus this test cannot reach a real host
            real = await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"])
        except api.Error:
            pytest.skip("Chromium is not installed")
        finished, failed = [], []

        class Watched:
            def is_connected(self):
                return True

            async def new_context(self, **kw):
                context = await real.new_context(**kw)
                context.on("requestfinished", lambda r: finished.append(r.url))
                context.on("requestfailed", lambda r: failed.append((r.url, r.failure)))
                return context

        async def get_browser():
            return Watched()

        monkeypatch.setattr("backend.api.routes_resumes._get_browser", get_browser)
        try:
            await _snapshots().create_snapshot(
                test_db, data.package.id, job_text=JOB_TEXT, form_text=FORM_TEXT)
        finally:
            await real.close()

    assert [u for u in finished if u.startswith("http")] == []
    # ERR_FAILED is the abort of the guard. A DNS error shows that the request left the page.
    assert [f for f in failed if f[1] != "net::ERR_FAILED"] == []
    [copy] = _rows("PackageSnapshot", package_id=data.package.id)
    for pdf in (copy.cv_pdf, copy.cover_letter_pdf):
        assert pdf.startswith(b"%PDF")
        assert CONTACT_URL.encode() in pdf
        assert TRACER_HOST.encode() not in pdf


# ── Delete the copies (AC-31) ────────────────────────────────────────────────

def _sent(db, *, status="submitted"):
    """A sent package with two copies and two Submissions, and each field to erase."""
    data = _prepared(
        db, status=status, submitted_at=NOW, submitted_via="approval",
        form_structure={"questions": []}, open_items=[{"code": "x"}],
        reason_detail="Test detail")
    data.copies = [make_snapshot(db, data.package, version=v) for v in (1, 2)]
    done = dict(reason_detail="Test detail", finished_at=NOW, started_at=NOW)
    data.submissions = [
        make_submission(db, data.package, data.copies[0], status="cancelled",
                        reason_code="removed_from_queue", **done),
        make_submission(db, data.package, data.copies[1], status="confirmed",
                        confirmation_text="Thank you", **done)]
    return data


def test_deletion_keeps_only_the_record_fields(test_db):
    data = _sent(test_db)
    package_id = data.package.id

    result = _snapshots().delete_copies(test_db, package_id, now=NOW)

    assert result.id == package_id
    assert _rows("PackageSnapshot", package_id=package_id) == []
    assert not _exists("Resume", data.tailored)
    assert not _exists("CoverLetter", data.letter)
    assert _exists("Resume", data.master)

    [package] = _rows("ApplicationPackage", id=package_id)
    assert (package.form_url, package.form_structure, package.reason_detail) == (None, None, None)
    assert (package.answers, package.consents, package.facts, package.open_items) == (
        [], [], [], [])
    assert (package.company, package.title) == ("Example GmbH", "Backend Developer")
    assert (package.status, package.submitted_via) == ("submitted", "approval")
    assert package.submitted_at is not None
    assert package.copies_purged_at.replace(tzinfo=None) == NOW.replace(tzinfo=None)

    submissions = _rows("Submission", package_id=package_id)
    assert sorted(s.status for s in submissions) == ["cancelled", "confirmed"]
    for row in submissions:
        assert (row.snapshot_sha256, row.reason_detail, row.confirmation_text) == (
            None, None, None)
        assert row.mode == "approval"
        assert row.finished_at is not None


def test_second_deletion_gives_the_same_result(test_db):
    data = _sent(test_db)
    package_id = data.package.id
    first = _snapshots().delete_copies(test_db, package_id, now=NOW).copies_purged_at

    second = _snapshots().delete_copies(test_db, package_id, now=NOW + timedelta(days=1))

    assert second.copies_purged_at.replace(tzinfo=None) == first.replace(tzinfo=None)


async def test_deletion_of_a_new_copy_saves_the_new_time(test_db):
    data = _sent(test_db)
    package_id, later = data.package.id, NOW + timedelta(days=30)
    _snapshots().delete_copies(test_db, package_id, now=NOW)
    data.package.resume_id = data.master.id
    test_db.commit()
    await _create(test_db, package_id)

    result = _snapshots().delete_copies(test_db, package_id, now=later)

    assert result.copies_purged_at.replace(tzinfo=None) == later.replace(tzinfo=None)


async def test_a_database_error_that_is_no_version_conflict_is_not_hidden(test_db):
    data = _prepared(test_db)

    with pytest.raises(IntegrityError):
        await _create(test_db, data.package.id, job_text=None)

    assert _rows("PackageSnapshot") == []


def _link(db, token, **documents):
    return _save(db, _models().TracerLink(
        token=token, destination_url=CONTACT_URL, source_label="GitHub", **documents))


def test_deletion_keeps_a_tracer_link_that_a_kept_document_uses(test_db):
    data = _prepared(test_db)
    own_letter = _letter(test_db, data.job, None, name="Own letter")
    shared = _link(test_db, "shared", resume_id=data.tailored.id, cover_letter_id=own_letter.id)
    _link(test_db, "only", resume_id=data.tailored.id)

    _snapshots().delete_copies(test_db, data.package.id)

    [link] = _rows("TracerLink")
    assert (link.id, link.resume_id, link.cover_letter_id) == (shared.id, None, own_letter.id)


@pytest.mark.parametrize("another_cv", [True, False])
def test_the_tailored_score_goes_away_with_the_last_tailored_cv(test_db, another_cv):
    data = _prepared(test_db)
    data.job.cv_scores = {"Tailored": 90, "Master CV": 70}
    test_db.commit()
    if another_cv:
        _resume(test_db, data.job, name="Own CV")

    _snapshots().delete_copies(test_db, data.package.id)

    [job] = _rows("Job", id=data.job.id)
    assert ("Tailored" in job.cv_scores) is another_cv
    assert job.cv_scores["Master CV"] == 70


@pytest.mark.parametrize("status", ["unconfirmed", "failed", "handoff", None])
def test_deletion_is_allowed_without_a_live_submission(test_db, status):
    data = _prepared(test_db, status="handoff")
    copy = make_snapshot(test_db, data.package)
    if status:
        make_submission(test_db, data.package, copy, status=status)

    _snapshots().delete_copies(test_db, data.package.id)

    assert _rows("PackageSnapshot", package_id=data.package.id) == []


@pytest.mark.parametrize("status", ["queued", "running", "clicking"])
def test_deletion_refuses_a_live_submission(test_db, status):
    data = _prepared(test_db, status="approved")
    copy = make_snapshot(test_db, data.package)
    submission = make_submission(test_db, data.package, copy, status=status)
    package_id, copy_id, sha256 = data.package.id, copy.id, copy.sha256

    with pytest.raises(_repo().InvalidState):
        _snapshots().delete_copies(test_db, package_id)
    test_db.rollback()

    assert _exists("PackageSnapshot", copy_id)
    assert _exists("Resume", data.tailored)
    assert _exists("CoverLetter", data.letter)
    [package] = _rows("ApplicationPackage", id=package_id)
    assert (package.copies_purged_at, package.form_url) == (None, FORM_URL)
    assert _rows("Submission", id=submission.id)[0].snapshot_sha256 == sha256


def test_deletion_keeps_the_master_cv_that_the_package_uses(test_db):
    job = make_job(test_db)
    master = _resume(test_db, None, is_base=True)
    package = make_package(test_db, job, resume_id=master.id)

    _snapshots().delete_copies(test_db, package.id)

    assert _exists("Resume", master)


def test_deletion_keeps_documents_that_another_package_uses(test_db):
    data = _prepared(test_db)
    other_job = make_job(test_db)
    make_package(test_db, other_job, resume_id=data.tailored.id, cover_letter_id=data.letter.id)

    _snapshots().delete_copies(test_db, data.package.id)

    assert _exists("Resume", data.tailored)
    assert _exists("CoverLetter", data.letter)


def test_deletion_keeps_documents_of_another_job(test_db):
    job, other_job = make_job(test_db), make_job(test_db)
    resume = _resume(test_db, other_job)
    letter = _letter(test_db, other_job, resume)
    package = make_package(test_db, job, resume_id=resume.id, cover_letter_id=letter.id)

    _snapshots().delete_copies(test_db, package.id)

    assert _exists("Resume", resume)
    assert _exists("CoverLetter", letter)


def test_deletion_keeps_documents_that_the_package_does_not_use(test_db):
    data = _prepared(test_db)
    own_resume = _resume(test_db, data.job, name="Own CV")
    own_letter = _letter(test_db, data.job, data.tailored, name="Own letter")

    _snapshots().delete_copies(test_db, data.package.id)

    assert _exists("Resume", own_resume)
    assert _exists("CoverLetter", own_letter)
    assert not _exists("Resume", data.tailored)


def test_deletion_removes_the_documents_after_the_job_is_deleted(test_db):
    data = _prepared(test_db)
    for row in (data.package, data.tailored, data.letter):
        row.job_id = None
    test_db.commit()

    _snapshots().delete_copies(test_db, data.package.id)

    assert not _exists("Resume", data.tailored)
    assert not _exists("CoverLetter", data.letter)


@pytest.mark.parametrize("broken", [
    "DELETE FROM package_snapshots", "DELETE FROM resumes", "DELETE FROM cover_letters",
    "UPDATE application_packages", "UPDATE submissions"])
def test_a_failed_step_leaves_all_data(test_db, broken):
    data = _sent(test_db)
    package_id = data.package.id
    snapshots = _snapshots()

    class Broken(Exception):
        pass

    def fail(conn, cursor, statement, *args):
        if statement.startswith(broken):
            raise Broken(statement)

    engine = _models().engine
    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(Broken):
            snapshots.delete_copies(test_db, package_id)
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    test_db.rollback()

    assert len(_rows("PackageSnapshot", package_id=package_id)) == 2
    assert _exists("Resume", data.tailored)
    assert _exists("CoverLetter", data.letter)
    [package] = _rows("ApplicationPackage", id=package_id)
    assert (package.copies_purged_at, package.form_url) == (None, FORM_URL)
    assert all(s.snapshot_sha256 for s in _rows("Submission", package_id=package_id))


async def test_logs_have_no_company_title_or_text(test_db, caplog):
    data = _prepared(test_db, company="Secretive Works AG", title="Zeppelin Pilot")

    with caplog.at_level(logging.DEBUG, logger="jobnavigator"):
        await _create(test_db, data.package.id, job_text="hidden job words")
        _snapshots().delete_copies(test_db, data.package.id)

    for word in ("Secretive Works", "Zeppelin Pilot", "hidden job words", "Erika Muster"):
        assert word not in caplog.text


# ── Two requests at the same time ────────────────────────────────────────────

def _seed(shared):
    factory, _, owner_id = shared
    with mt.use_account(owner_id), factory() as session:
        data = _prepared(session)
        return data.package.id, data.tailored.id


def test_two_concurrent_copies_get_two_versions(shared_db):
    factory, _, owner_id = shared_db
    package_id, _ = _seed(shared_db)
    _snapshots()

    outcomes = _race(shared_db, "package_snapshots",
                     lambda s: asyncio.run(_create(s, package_id)).version)

    assert sorted(outcomes, key=repr) == [1, 2], outcomes
    m = _models()
    with mt.use_account(owner_id), factory() as session:
        assert [r.version for r in session.query(m.PackageSnapshot).all()] == [2]


def test_copies_deleted_during_the_render_stay_deleted(shared_db):
    factory, _, owner_id = shared_db
    package_id, _ = _seed(shared_db)
    repo, snapshots = _repo(), _snapshots()
    done = []

    def delete_once():
        if not done:
            with factory() as other:
                snapshots.delete_copies(other, package_id)
            done.append(True)

    with mt.use_account(owner_id), factory() as session:
        with pytest.raises((repo.InvalidState, repo.NotFound)):
            asyncio.run(_create(session, package_id, FakeRenderer(during=delete_once)))

    m = _models()
    with mt.use_account(owner_id), factory() as session:
        assert session.query(m.PackageSnapshot).count() == 0


@pytest.mark.parametrize("first", ["deletion", "approval"])
def test_deletion_and_approval_at_the_same_time_stay_consistent(shared_db, first):
    """The first call stops before its change. The second one must wait for its lock."""
    factory, engine, owner_id = shared_db
    if engine.dialect.name != "postgresql":
        pytest.skip("SQLite has no row locks")
    repo, snapshots = _repo(), _snapshots()
    with mt.use_account(owner_id), factory() as session:
        data = _prepared(session)
        package_id = data.package.id
        snapshot_id = make_snapshot(session, data.package).id
    calls = {
        "deletion": lambda s: snapshots.delete_copies(s, package_id),
        "approval": lambda s: repo.enqueue_submission(s, package_id, snapshot_id),
    }
    second = next(name for name in calls if name != first)
    pause_at = {"deletion": "DELETE FROM package_snapshots",
                "approval": "INSERT INTO submissions"}[first]
    inside, go_on, errors = threading.Event(), threading.Event(), {}

    def pause(conn, cursor, statement, *args):
        if statement.startswith(pause_at) and not inside.is_set():
            inside.set()
            go_on.wait(timeout=10)

    def run(name):
        try:
            with mt.use_account(owner_id), factory() as session:
                calls[name](session)
        except Exception as error:   # the test asserts on the type
            errors[name] = error

    event.listen(engine, "before_cursor_execute", pause)
    try:
        leader = threading.Thread(target=run, args=(first,), daemon=True)
        follower = threading.Thread(target=run, args=(second,), daemon=True)
        leader.start()
        assert inside.wait(timeout=10), errors
        follower.start()
        follower.join(timeout=1.5)
        go_on.set()
        leader.join(timeout=30)
        follower.join(timeout=30)
    finally:
        event.remove(engine, "before_cursor_execute", pause)

    assert list(errors) == [second], errors
    assert isinstance(errors[second], (repo.InvalidState, repo.NotFound)), errors
    m = _models()
    with mt.use_account(owner_id), factory() as session:
        queued = session.query(m.Submission).filter(m.Submission.status == "queued").count()
        copies = session.query(m.PackageSnapshot).count()
    assert (queued, copies) == ((0, 0) if first == "deletion" else (1, 1))


@pytest.mark.parametrize("first", ["deletion", "result"])
def test_deletion_and_a_result_at_the_same_time_give_no_deadlock(shared_db, first):
    """Each call stops after its first row lock, so opposite lock orders give a deadlock."""
    factory, engine, owner_id = shared_db
    if engine.dialect.name != "postgresql":
        pytest.skip("SQLite has no row locks")
    repo, snapshots = _repo(), _snapshots()
    with mt.use_account(owner_id), factory() as session:
        data = _prepared(session, status="unconfirmed")
        package_id = data.package.id
        copy = make_snapshot(session, data.package)
        submission_id = make_submission(
            session, data.package, copy, status="unconfirmed", finished_at=NOW).id
    calls = {
        "deletion": lambda s: snapshots.delete_copies(s, package_id),
        "result": lambda s: repo.advance_submission(s, submission_id, "confirmed"),
    }
    second = next(name for name in calls if name != first)
    inside, errors, local = threading.Event(), {}, threading.local()

    def wait_after_first_lock(conn, cursor, statement, *args):
        if "FOR NO KEY UPDATE" in statement and not getattr(local, "done", False):
            local.done = True
            if inside.is_set():
                return
            inside.set()
            threading.Event().wait(1.0)   # the other call can take its first lock now

    def run(name):
        try:
            with mt.use_account(owner_id), factory() as session:
                calls[name](session)
        except Exception as error:   # the test asserts on the type
            errors[name] = error

    event.listen(engine, "after_cursor_execute", wait_after_first_lock)
    try:
        threads = [threading.Thread(target=run, args=(n,), daemon=True) for n in (first, second)]
        threads[0].start()
        assert inside.wait(timeout=10), errors
        threads[1].start()
        for thread in threads:
            thread.join(timeout=30)
    finally:
        event.remove(engine, "after_cursor_execute", wait_after_first_lock)

    assert errors == {}
    m = _models()
    with mt.use_account(owner_id), factory() as session:
        assert session.query(m.PackageSnapshot).count() == 0
        assert session.query(m.Submission.status).scalar() == "confirmed"
        assert session.query(m.ApplicationPackage.status).scalar() == "submitted"
