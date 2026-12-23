"""automatic-application T7: packages, the Submission queue and the tracker row.

Interface of backend.apply.repo that these tests use. Each function takes the session first and
commits its change.
  create_package(db, *, job_id, company, title, origin="manual") -> (package, created)
  get_package(db, package_id) / get_submission(db, submission_id) -> row or None
  list_packages(db, *, statuses=None, after=None, before=None, limit=20)
      -> object with items, has_next, has_prev, next_cursor
  set_package_status(db, package_id, status, *, reason_code=None) -> package
  enqueue_submission(db, package_id, snapshot_id, *, mode="approval", now=None) -> submission
  cancel_submission(db, submission_id, *, now=None) -> submission   (queued only)
  advance_submission(db, submission_id, status, *, reason_code=None, confirmation_text=None,
                     now=None) -> submission
  submission_records(db, mode) -> list of SubmissionRecord
  mark_submitted_manually(db, package_id, *, submitted_at=None, now=None) -> package
  create_tracker_row(db, package_id) -> Application
  find_same_role(db, package_id, *, now=None)
      -> list of objects with package_id, application_id, title, submitted_at
  NotFound, InvalidState, SubmissionExists(.submission_id)

The race tests use two threads on a SQLite file, and also on PostgreSQL when TEST_PG_URL is set.
"""
import ast
import importlib
import logging
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.accounts import context as mt
from backend.apply.domain.conditions import three_failures_in_a_row, trial_run
from backend.tests.apply_fixtures import make_job, make_package, make_snapshot
from backend.tests.test_apply_models_settings import PG_URL, pg_schema  # noqa: F401 (fixture)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)


def _repo():
    return importlib.import_module("backend.apply.repo")


def _models():
    return importlib.import_module("backend.models.db")


def _utc(moment):
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _fresh(model_name, row_id):
    """The row as a new session reads it."""
    m = _models()
    with m.SessionLocal() as session:
        return session.get(getattr(m, model_name), row_id)


def _tracker_rows(db):
    db.expire_all()
    return db.query(_models().Application).all()


def _ready(db, job_values=None, **kw):
    """A `ready` package with its copy."""
    job = make_job(db, **(job_values or {}))
    package = make_package(db, job, **kw)
    return job, package, make_snapshot(db, package)


def _queued(db, mode="approval", now=NOW, **kw):
    job, package, snapshot = _ready(db, **kw)
    submission = _repo().enqueue_submission(db, package.id, snapshot.id, mode=mode, now=now)
    return job, package, submission


def _send(db, result, mode="approval", now=NOW, reason_code=None, **kw):
    """A Submission that goes through the queue to `result`."""
    if result in ("failed", "handoff"):
        reason_code = reason_code or "technical_failure"
    job, package, submission = _queued(db, mode=mode, now=now, **kw)
    repo = _repo()
    repo.advance_submission(db, submission.id, "running", now=now)
    if result != "failed":
        repo.advance_submission(db, submission.id, "clicking", now=now)
    repo.advance_submission(db, submission.id, result, reason_code=reason_code, now=now)
    return job, package, submission


@pytest.fixture
def stranger(test_db):
    """`with stranger() as session:` acts as another account, only in that block."""
    m = _models()
    other = m.Account(name="Other", role="member", color=m.ACCOUNT_COLORS[1])
    test_db.add(other)
    test_db.commit()
    other_id = other.id

    @contextmanager
    def as_stranger():
        with mt.use_account(other_id), m.SessionLocal() as session:
            yield session
    return as_stranger


# ── Packages ─────────────────────────────────────────────────────────────────

def test_create_package_makes_one_preparing_package_for_each_job(test_db):
    repo = _repo()
    job = make_job(test_db)

    first, created = repo.create_package(test_db, job_id=job.id, company="Example GmbH",
                                         title="Backend Developer")
    second, created_again = repo.create_package(test_db, job_id=job.id, company="Changed AG",
                                                title="Changed")

    assert (created, created_again) == (True, False)
    assert second.id == first.id
    assert (second.company, second.title) == ("Example GmbH", "Backend Developer")
    stored = _fresh("ApplicationPackage", first.id)
    assert (stored.status, stored.origin, stored.company_key) == ("preparing", "manual", "example")
    assert test_db.query(_models().ApplicationPackage).count() == 1


def test_create_package_without_an_employer_keeps_the_company_empty(test_db):
    job = make_job(test_db)

    package, _ = _repo().create_package(test_db, job_id=job.id, company=None, title="Developer")

    assert package.company is None
    assert not package.company_key


def test_set_package_status_saves_an_allowed_transition(test_db):
    package = make_package(test_db, make_job(test_db), status="preparing")

    _repo().set_package_status(test_db, package.id, "paused", reason_code="ai_unavailable")

    stored = _fresh("ApplicationPackage", package.id)
    assert (stored.status, stored.reason_code) == ("paused", "ai_unavailable")


@pytest.mark.parametrize("old,new", [("preparing", "approved"), ("submitted", "ready"),
                                     ("closed", "preparing"), ("ready", "submitted")])
def test_set_package_status_rejects_a_forbidden_transition(test_db, old, new):
    repo = _repo()
    package = make_package(test_db, make_job(test_db), status=old)

    with pytest.raises(repo.InvalidState):
        repo.set_package_status(test_db, package.id, new)

    assert _fresh("ApplicationPackage", package.id).status == old


@pytest.mark.parametrize("old,new", [("ready", "approved"), ("unconfirmed", "ready"),
                                     ("approved", "preparing"), ("handoff", "submitted")])
def test_set_package_status_leaves_the_sending_states_to_the_sending(test_db, old, new):
    """These transitions exist, but only a Submission or a manual sending can make them."""
    repo = _repo()
    package = make_package(test_db, make_job(test_db), status=old)

    with pytest.raises(repo.InvalidState):
        repo.set_package_status(test_db, package.id, new)

    assert _fresh("ApplicationPackage", package.id).status == old


def test_the_reason_detail_goes_away_with_its_reason(test_db):
    repo = _repo()
    _, package, snapshot = _ready(test_db)
    repo.set_package_status(test_db, package.id, "preparing")
    repo.set_package_status(test_db, package.id, "ready", reason_code="blocklist_match",
                            reason_detail="Entry: Example GmbH")
    assert _fresh("ApplicationPackage", package.id).reason_detail == "Entry: Example GmbH"

    submission = repo.enqueue_submission(test_db, package.id, snapshot.id)
    assert _fresh("ApplicationPackage", package.id).reason_detail is None
    repo.advance_submission(test_db, submission.id, "running")
    repo.advance_submission(test_db, submission.id, "handoff", reason_code="captcha_required",
                            reason_detail="Invented detail")
    assert _fresh("ApplicationPackage", package.id).reason_detail == "Invented detail"
    assert _fresh("Submission", submission.id).reason_detail == "Invented detail"
    repo.mark_submitted_manually(test_db, package.id)
    assert _fresh("ApplicationPackage", package.id).reason_detail is None


def test_a_code_that_does_not_exist_is_refused(test_db):
    """The database has no list of codes (data-model.md), and a bad code gives a wrong state."""
    repo = _repo()
    _, package, snapshot = _ready(test_db)
    with pytest.raises(ValueError):
        repo.create_package(test_db, job_id=make_job(test_db).id, company="X", title="Y",
                            origin="manuel")
    with pytest.raises(ValueError):
        repo.set_package_status(test_db, package.id, "needs_input", reason_code="answer_missing")
    with pytest.raises(ValueError):
        repo.enqueue_submission(test_db, package.id, snapshot.id, mode="aproval")
    submission = repo.enqueue_submission(test_db, package.id, snapshot.id)
    repo.advance_submission(test_db, submission.id, "running")
    for status, reason in (("cancelled", "content_chnged"), ("handoff", None), ("failed", None),
                           ("cancelled", None)):
        with pytest.raises(ValueError):
            repo.advance_submission(test_db, submission.id, status, reason_code=reason)
    assert _fresh("Submission", submission.id).status == "running"


def test_only_the_newest_copy_can_be_sent(test_db):
    repo = _repo()
    _, package, old = _ready(test_db)
    new = make_snapshot(test_db, package, version=2)

    with pytest.raises(repo.InvalidState):
        repo.enqueue_submission(test_db, package.id, old.id)

    assert repo.enqueue_submission(test_db, package.id, new.id).snapshot_id == new.id


def test_the_rows_of_the_caller_are_saved_with_the_approval(test_db):
    repo, m = _repo(), _models()
    _, package, snapshot = _ready(test_db)

    def confirmation():
        return m.RoleConfirmation(package_id=package.id)

    repo.enqueue_submission(test_db, package.id, snapshot.id, rows=[confirmation()])
    with pytest.raises(repo.SubmissionExists):
        repo.enqueue_submission(test_db, package.id, snapshot.id, rows=[confirmation()])

    assert test_db.query(m.RoleConfirmation).count() == 1


def test_cancel_queued_is_one_transaction_and_leaves_running_submissions(test_db):
    """The rule of a removed answer (data-model.md): a running Submission finishes."""
    repo, m = _repo(), _models()
    queued = [_queued(test_db)[2].id for _ in range(2)]
    running = _queued(test_db)[2].id
    repo.advance_submission(test_db, running, "running")
    commits = []
    event.listen(test_db, "after_commit", lambda _: commits.append(1))

    cancelled = repo.cancel_queued(test_db, [*queued, running, uuid.uuid4()],
                                   reason_code="answer_removed")

    assert sorted(cancelled) == sorted(queued)
    assert len(commits) == 1
    for submission_id in queued:
        row = _fresh("Submission", submission_id)
        assert (row.status, row.reason_code) == ("cancelled", "answer_removed")
        assert row.finished_at
        assert _fresh("ApplicationPackage", row.package_id).status == "needs_input"
    assert _fresh("Submission", running).status == "running"


# ── List pages ───────────────────────────────────────────────────────────────

def _five_packages(db):
    """Newest first. Two rows have the same `updated_at`."""
    ages = (1, 2, 3, 3, 4)
    rows = [make_package(db, make_job(db), title=f"Role {i}", updated_at=NOW - age * MINUTE,
                         status="needs_input" if i == 4 else "ready")
            for i, age in enumerate(ages)]
    return [row.id for row in rows]


def test_list_packages_pages_go_forward_and_back_newest_first(test_db):
    repo = _repo()
    ids = _five_packages(test_db)

    pages = [repo.list_packages(test_db, limit=2)]
    while pages[-1].has_next and len(pages) < 5:
        pages.append(repo.list_packages(test_db, after=pages[-1].next_cursor, limit=2))
    seen = [p.id for page in pages for p in page.items]

    assert [len(page.items) for page in pages] == [2, 2, 1]
    assert sorted(seen) == sorted(ids)
    assert seen[:2] == ids[:2] and seen[-1] == ids[4]
    assert [page.has_prev for page in pages] == [False, True, True]
    assert pages[-1].next_cursor is None
    back = repo.list_packages(test_db, before=pages[0].next_cursor, limit=2)
    assert [p.id for p in back.items] == seen[:1]   # before the last item of page 1
    assert back.has_next is True and back.has_prev is False


def test_list_packages_filters_by_statuses(test_db):
    repo = _repo()
    ids = _five_packages(test_db)

    only = repo.list_packages(test_db, statuses=["needs_input"])
    both = repo.list_packages(test_db, statuses=["needs_input", "ready"])

    assert [p.id for p in only.items] == [ids[4]]
    assert (only.has_next, only.has_prev, only.next_cursor) == (False, False, None)
    assert len(both.items) == 5


def test_list_packages_does_not_read_the_pdf_columns(test_db):
    repo = _repo()
    _queued(test_db)
    test_db.expunge_all()
    statements = []

    def capture(conn, cursor, statement, *args):
        statements.append(statement)

    engine = _models().engine
    event.listen(engine, "before_cursor_execute", capture)
    try:
        page = repo.list_packages(test_db)
        [(p.id, p.company, p.title, p.status) for p in page.items]
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert len(page.items) == 1 and statements
    assert not [s for s in statements if "cv_pdf" in s or "cover_letter_pdf" in s]


# ── Submission queue ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["approval", "unattended"])
def test_enqueue_submission_saves_a_queued_row_and_approves_the_package(test_db, mode):
    _, package, submission = _queued(test_db, mode=mode)

    stored = _fresh("Submission", submission.id)
    assert (stored.status, stored.mode, stored.package_id) == ("queued", mode, package.id)
    assert stored.snapshot_sha256 == _fresh("PackageSnapshot", stored.snapshot_id).sha256
    if mode == "approval":
        assert _utc(stored.approved_at) == NOW
    else:
        assert stored.approved_at is None
    assert _fresh("ApplicationPackage", package.id).status == "approved"


@pytest.mark.parametrize("result", ["queued", "running", "unconfirmed", "confirmed"])
def test_enqueue_a_second_live_submission_names_the_existing_one(test_db, result):
    repo = _repo()
    if result == "queued":
        _, package, first = _queued(test_db)
    elif result == "running":
        _, package, first = _queued(test_db)
        repo.advance_submission(test_db, first.id, "running")
    else:
        _, package, first = _send(test_db, result)
    snapshot_id = first.snapshot_id

    with pytest.raises(repo.SubmissionExists) as error:
        repo.enqueue_submission(test_db, package.id, snapshot_id)

    assert error.value.submission_id == first.id
    assert test_db.query(_models().Submission).count() == 1


def test_enqueue_rejects_a_package_that_is_not_ready(test_db):
    repo = _repo()
    _, package, snapshot = _ready(test_db, status="needs_input")

    with pytest.raises(repo.InvalidState):
        repo.enqueue_submission(test_db, package.id, snapshot.id)

    assert test_db.query(_models().Submission).count() == 0


def test_enqueue_rejects_the_copy_of_another_package(test_db):
    repo = _repo()
    _, package, _ = _ready(test_db)
    _, _, other_snapshot = _ready(test_db)

    with pytest.raises(repo.NotFound):
        repo.enqueue_submission(test_db, package.id, other_snapshot.id)


def test_cancel_returns_the_package_to_ready_and_allows_a_new_submission(test_db):
    repo = _repo()
    _, package, submission = _queued(test_db)

    repo.cancel_submission(test_db, submission.id, now=NOW)
    again = repo.enqueue_submission(test_db, package.id, submission.snapshot_id)

    stored = _fresh("Submission", submission.id)
    assert (stored.status, stored.reason_code) == ("cancelled", "removed_from_queue")
    assert again.id != submission.id
    assert _fresh("ApplicationPackage", package.id).status == "approved"


@pytest.mark.parametrize("steps", [("running",), ("running", "clicking")])
def test_cancel_rejects_a_submission_that_is_not_queued(test_db, steps):
    repo = _repo()
    _, _, submission = _queued(test_db)
    for step in steps:
        repo.advance_submission(test_db, submission.id, step)

    with pytest.raises(repo.InvalidState):
        repo.cancel_submission(test_db, submission.id)

    assert _fresh("Submission", submission.id).status == steps[-1]


def test_a_running_submission_cannot_go_back_to_the_queue(test_db):
    repo = _repo()
    _, package, submission = _queued(test_db, mode="unattended")
    repo.advance_submission(test_db, submission.id, "running", now=NOW)

    with pytest.raises(repo.InvalidState):
        repo.advance_submission(test_db, submission.id, "queued")

    assert _fresh("Submission", submission.id).status == "running"
    assert _fresh("ApplicationPackage", package.id).status == "approved"


@pytest.mark.parametrize("result,reason,package_status", [
    ("unconfirmed", None, "unconfirmed"),
    ("handoff", "captcha_required", "handoff"),
    ("failed", "technical_failure", "handoff"),
    ("cancelled", "vacancy_closed", "closed"),
    ("cancelled", "content_changed", "preparing"),
    ("cancelled", "answer_removed", "needs_input"),
])
def test_a_result_without_confirmation_updates_the_package_and_makes_no_tracker_row(
        test_db, result, reason, package_status):
    repo = _repo()
    _, package, submission = _queued(test_db)
    repo.advance_submission(test_db, submission.id, "running", now=NOW)
    if result == "unconfirmed":
        repo.advance_submission(test_db, submission.id, "clicking", now=NOW)

    repo.advance_submission(test_db, submission.id, result, reason_code=reason, now=NOW)

    stored = _fresh("Submission", submission.id)
    assert (stored.status, stored.reason_code) == (result, reason)
    assert _utc(stored.started_at) == NOW and _utc(stored.finished_at) == NOW
    assert _fresh("ApplicationPackage", package.id).status == package_status
    assert _tracker_rows(test_db) == []


@pytest.mark.parametrize("mode", ["approval", "unattended"])
def test_a_confirmed_submission_keeps_its_record_and_makes_the_tracker_row(test_db, mode):
    repo = _repo()
    job, package, submission = _queued(test_db, mode=mode)
    approved_sha = submission.snapshot_sha256
    repo.advance_submission(test_db, submission.id, "running", now=NOW)
    repo.advance_submission(test_db, submission.id, "clicking", now=NOW + MINUTE)

    repo.advance_submission(test_db, submission.id, "confirmed",
                            confirmation_text="Thank you", now=NOW + 2 * MINUTE)

    stored = _fresh("Submission", submission.id)
    assert (stored.status, stored.mode, stored.confirmation_text) == ("confirmed", mode, "Thank you")
    assert stored.snapshot_sha256 == approved_sha and stored.snapshot_id is not None
    assert _utc(stored.clicked_at) == NOW + MINUTE
    assert _utc(stored.finished_at) == NOW + 2 * MINUTE
    saved = _fresh("ApplicationPackage", package.id)
    assert (saved.status, saved.submitted_via) == ("submitted", mode)
    assert _utc(saved.submitted_at) == NOW + 2 * MINUTE
    (row,) = _tracker_rows(test_db)
    assert (row.job_id, row.status, saved.application_id) == (job.id, "applied", row.id)
    assert _utc(row.applied_at) == NOW + 2 * MINUTE
    assert [t["to"] for t in row.status_transitions] == ["applied"]


# ── Actual result of an unconfirmed Submission and manual sending ────────────

def test_a_repeated_confirmation_makes_no_second_tracker_row(test_db):
    repo = _repo()
    _, package, submission = _send(test_db, "unconfirmed")
    repo.advance_submission(test_db, submission.id, "confirmed", now=NOW + DAY)

    with pytest.raises(repo.InvalidState):
        repo.advance_submission(test_db, submission.id, "confirmed", now=NOW + 2 * DAY)
    again = repo.create_tracker_row(test_db, package.id)

    (row,) = _tracker_rows(test_db)
    assert again.id == row.id
    stored = _fresh("Submission", submission.id)
    assert _utc(stored.resolved_at) == NOW + DAY
    assert _fresh("ApplicationPackage", package.id).status == "submitted"


def test_not_received_fails_the_submission_and_allows_a_new_one(test_db):
    repo = _repo()
    _, package, submission = _send(test_db, "unconfirmed")

    repo.advance_submission(test_db, submission.id, "failed", reason_code="not_received",
                            now=NOW + DAY)
    assert _fresh("ApplicationPackage", package.id).status == "ready"
    again = repo.enqueue_submission(test_db, package.id, submission.snapshot_id)

    assert again.id != submission.id
    assert _tracker_rows(test_db) == []


@pytest.mark.parametrize("status", ["ready", "approved", "unconfirmed", "handoff"])
def test_create_tracker_row_needs_a_submitted_package(test_db, status):
    repo = _repo()
    package = make_package(test_db, make_job(test_db), status=status)

    with pytest.raises(repo.InvalidState):
        repo.create_tracker_row(test_db, package.id)

    assert _tracker_rows(test_db) == []


def test_an_existing_tracker_row_of_the_job_is_used_again(test_db):
    job, package, submission = _queued(test_db)
    row = _models().Application(job_id=job.id, status="interview")
    test_db.add(row)
    test_db.commit()
    repo = _repo()
    repo.advance_submission(test_db, submission.id, "running")
    repo.advance_submission(test_db, submission.id, "clicking")

    repo.advance_submission(test_db, submission.id, "confirmed")

    (only,) = _tracker_rows(test_db)
    assert (only.id, only.status) == (row.id, "interview")
    assert _fresh("ApplicationPackage", package.id).application_id == row.id


def test_a_confirmation_for_a_deleted_job_is_saved_without_a_tracker_row(test_db):
    """`applications.job_id` is NOT NULL: a package without a job cannot have a row."""
    repo = _repo()
    _, package, submission = _queued(test_db)
    repo.advance_submission(test_db, submission.id, "running")
    repo.advance_submission(test_db, submission.id, "clicking")
    package.job_id = None
    test_db.commit()

    repo.advance_submission(test_db, submission.id, "confirmed")

    assert _fresh("ApplicationPackage", package.id).status == "submitted"
    assert _tracker_rows(test_db) == []


def test_a_manual_submission_after_handoff_makes_one_tracker_row(test_db):
    repo = _repo()
    job, package, _ = _ready(test_db, status="handoff")
    sent_at = NOW - DAY

    repo.mark_submitted_manually(test_db, package.id, submitted_at=sent_at, now=NOW)
    with pytest.raises(repo.InvalidState):
        repo.mark_submitted_manually(test_db, package.id, now=NOW)

    saved = _fresh("ApplicationPackage", package.id)
    assert (saved.status, saved.submitted_via) == ("submitted", "manual")
    assert _utc(saved.submitted_at) == sent_at
    (row,) = _tracker_rows(test_db)
    assert (row.job_id, saved.application_id) == (job.id, row.id)
    assert _utc(row.applied_at) == sent_at
    assert repo.submission_records(test_db, "approval") == []   # not in the Trial Run


@pytest.mark.parametrize("status", ["ready", "approved", "unconfirmed"])
def test_a_manual_submission_is_allowed_only_after_handoff(test_db, status):
    repo = _repo()
    package = make_package(test_db, make_job(test_db), status=status)

    with pytest.raises(repo.InvalidState):
        repo.mark_submitted_manually(test_db, package.id)

    assert _fresh("ApplicationPackage", package.id).status == status
    assert _tracker_rows(test_db) == []


def test_only_one_function_creates_the_tracker_row():
    """One `Application(...)` call in backend/apply, in `create_tracker_row`."""
    root = Path(__file__).resolve().parents[1] / "apply"
    creators = []
    for path in root.rglob("*.py"):
        for function in ast.walk(ast.parse(path.read_text())):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.Call) and getattr(
                        node.func, "id", getattr(node.func, "attr", None)) == "Application":
                    creators.append((path.name, function.name))

    assert creators == [("repo.py", "create_tracker_row")]


# ── Last results of a mode ───────────────────────────────────────────────────

def test_submission_records_feed_the_trial_run_count(test_db):
    repo = _repo()
    _send(test_db, "confirmed", now=NOW - 3 * DAY)
    _, _, marked = _send(test_db, "confirmed", now=NOW - 2 * DAY)
    _send(test_db, "confirmed", now=NOW - DAY)
    _send(test_db, "unconfirmed", now=NOW)
    _send(test_db, "confirmed", mode="unattended", now=NOW)
    _queued(test_db)   # not finished
    test_db.get(_models().Submission, marked.id).marked_error_at = NOW - DAY
    test_db.commit()

    records = repo.submission_records(test_db, "approval")

    assert sorted(r.status for r in records) == ["confirmed"] * 3 + ["unconfirmed"]
    assert {r.mode for r in records} == {"approval"}
    assert trial_run(records, None).confirmed == 2
    assert trial_run(records, NOW - 2 * DAY).confirmed == 1


def test_submission_records_feed_the_failure_series(test_db):
    repo = _repo()
    for age, result, reason in [(4, "failed", "technical_failure"), (3, "unconfirmed", None),
                                (2, "handoff", "captcha_required"),
                                (1, "failed", "technical_failure")]:
        _send(test_db, result, mode="unattended", now=NOW - age * DAY, reason_code=reason)

    records = repo.submission_records(test_db, "unattended")

    assert len(records) == 4
    assert three_failures_in_a_row(records, since=NOW - 5 * DAY) is True
    assert three_failures_in_a_row(records, since=NOW - 4 * DAY) is False


# ── The same role in 180 days (AC-23) ────────────────────────────────────────

TITLE = "Senior Backend Developer (m/w/d)"
SAME_TITLE = "Senior Backend Developer (f/m/x)"


def _new_application(db):
    return make_package(db, make_job(db), company="Example GmbH", company_key="example",
                        title=TITLE)


def _earlier(db, age, via="approval", **kw):
    values = {"company": "Example AG", "title": SAME_TITLE, "status": "submitted",
              "submitted_at": NOW - age, "submitted_via": via}
    return make_package(db, make_job(db), **{**values, **kw})


def _old_tracker_row(db, age, company="Example AG", title=SAME_TITLE):
    job = make_job(db, company=company, title=title)
    row = _models().Application(job_id=job.id, status="rejected", applied_at=NOW - age)
    db.add(row)
    db.commit()
    return row


@pytest.mark.parametrize("via", ["approval", "unattended", "manual"])
@pytest.mark.parametrize("age,found", [(180 * DAY - MINUTE, True), (180 * DAY + MINUTE, False)])
def test_same_role_finds_a_submitted_package_only_inside_180_days(test_db, via, age, found):
    repo = _repo()
    current = _new_application(test_db)
    earlier = _earlier(test_db, age, via=via)

    matches = repo.find_same_role(test_db, current.id, now=NOW)

    assert [m.package_id for m in matches] == ([earlier.id] if found else [])
    if found:
        assert (matches[0].title, _utc(matches[0].submitted_at)) == (SAME_TITLE, NOW - age)


@pytest.mark.parametrize("age,found", [(180 * DAY - MINUTE, True), (180 * DAY + MINUTE, False)])
def test_same_role_finds_an_unconfirmed_submission_without_a_tracker_row(test_db, age, found):
    repo = _repo()
    current = _new_application(test_db)
    _, earlier, _ = _send(test_db, "unconfirmed", now=NOW - age,
                          company="Example AG", title=SAME_TITLE)

    matches = repo.find_same_role(test_db, current.id, now=NOW)

    assert _tracker_rows(test_db) == []
    assert [m.package_id for m in matches] == ([earlier.id] if found else [])


@pytest.mark.parametrize("age,found", [(180 * DAY - MINUTE, True), (180 * DAY + MINUTE, False)])
def test_same_role_finds_an_old_tracker_row_only_inside_180_days(test_db, age, found):
    repo = _repo()
    current = _new_application(test_db)
    row = _old_tracker_row(test_db, age)

    matches = repo.find_same_role(test_db, current.id, now=NOW)

    assert [(m.package_id, m.application_id) for m in matches] == (
        [(None, row.id)] if found else [])


def test_same_role_lists_a_package_and_its_tracker_row_one_time(test_db):
    repo = _repo()
    current = _new_application(test_db)
    _, earlier, _ = _send(test_db, "confirmed", now=NOW - DAY,
                          job_values={"company": "Example AG", "title": SAME_TITLE},
                          company="Example AG", title=SAME_TITLE)

    matches = repo.find_same_role(test_db, current.id, now=NOW)

    assert [m.package_id for m in matches] == [earlier.id]


def test_same_role_ignores_other_companies_titles_and_unsent_packages(test_db):
    repo = _repo()
    current = _new_application(test_db)
    _earlier(test_db, DAY, company="Muster GmbH", company_key="muster")
    _earlier(test_db, DAY, title="Sales Manager")
    for status in ("ready", "handoff", "withdrawn"):
        _earlier(test_db, DAY, status=status, submitted_at=None, submitted_via=None)
    _send(test_db, "failed", now=NOW - DAY, company="Example AG", title=SAME_TITLE)
    _old_tracker_row(test_db, DAY, company="Muster GmbH")
    _old_tracker_row(test_db, DAY, title="Sales Manager")

    assert repo.find_same_role(test_db, current.id, now=NOW) == []


def test_same_role_does_not_give_the_tracker_row_of_the_same_job(test_db):
    """The same job is `apply.already_applied`, not the question about a different role."""
    repo, m = _repo(), _models()
    job, package, _ = _ready(test_db)
    test_db.add(m.Application(job_id=job.id, status="applied", applied_at=NOW - DAY))
    test_db.commit()

    assert repo.find_same_role(test_db, package.id, now=NOW) == []


@pytest.mark.parametrize("manual", [False, True])
def test_a_sent_job_has_the_status_applied(test_db, manual):
    """As in the other places that make a tracker row. The feed then shows the job as sent."""
    if manual:
        job, package, _ = _ready(test_db, status="handoff")
        _repo().mark_submitted_manually(test_db, package.id)
    else:
        job, _, _ = _send(test_db, "confirmed")
    assert _fresh("Job", job.id).status == "applied"


def test_a_manual_date_in_the_future_is_refused(test_db):
    repo = _repo()
    _, package, _ = _ready(test_db, status="handoff")
    with pytest.raises(ValueError):
        repo.mark_submitted_manually(test_db, package.id, submitted_at=NOW + DAY, now=NOW)
    assert _fresh("ApplicationPackage", package.id).status == "handoff"


# ── Account isolation (AC-22) and privacy ────────────────────────────────────

def test_a_foreign_account_sees_no_package_and_no_submission(test_db, stranger):
    repo = _repo()
    job, package, submission = _queued(test_db)
    handoff = make_package(test_db, make_job(test_db), status="handoff")

    with stranger() as other:
        assert repo.get_package(other, package.id) is None
        assert repo.get_submission(other, submission.id) is None
        assert repo.list_packages(other).items == []
        assert repo.submission_records(other, "approval") == []
        for call in (
            lambda: repo.set_package_status(other, package.id, "withdrawn"),
            lambda: repo.enqueue_submission(other, package.id, submission.snapshot_id),
            lambda: repo.cancel_submission(other, submission.id),
            lambda: repo.advance_submission(other, submission.id, "running"),
            lambda: repo.mark_submitted_manually(other, handoff.id),
            lambda: repo.create_tracker_row(other, package.id),
            lambda: repo.find_same_role(other, package.id),
            lambda: repo.create_package(other, job_id=job.id, company="X", title="Y"),
        ):
            with pytest.raises(repo.NotFound):
                call()
    assert repo.get_package(test_db, package.id).id == package.id
    assert _fresh("Submission", submission.id).status == "queued"


def test_same_role_does_not_see_a_foreign_application(test_db, stranger):
    repo = _repo()
    _earlier(test_db, DAY)
    _old_tracker_row(test_db, DAY)
    with stranger() as other:
        current = _new_application(other)

        assert repo.find_same_role(other, current.id, now=NOW) == []


@pytest.mark.parametrize("function", ["get_package", "get_submission"])
def test_get_of_an_unknown_id_gives_none(test_db, function):
    assert getattr(_repo(), function)(test_db, uuid.uuid4()) is None


def test_the_logs_have_no_company_and_no_title(test_db, caplog):
    repo = _repo()
    caplog.set_level(logging.DEBUG, logger="jobnavigator")
    job = make_job(test_db, company="Zebrafirma GmbH", title="Quokka Engineer")
    package, _ = repo.create_package(test_db, job_id=job.id, company=job.company, title=job.title)
    repo.set_package_status(test_db, package.id, "ready")
    snapshot = make_snapshot(test_db, package)
    submission = repo.enqueue_submission(test_db, package.id, snapshot.id)
    for step in ("running", "clicking", "confirmed"):
        repo.advance_submission(test_db, submission.id, step)
    repo.find_same_role(test_db, package.id)

    assert "Zebrafirma" not in caplog.text and "Quokka" not in caplog.text


# ── Two callers at the same time ─────────────────────────────────────────────

@pytest.fixture(params=["sqlite-file", "postgresql"])
def shared_db(request, tmp_path):
    """(session factory, engine, account id): each session has its own connection."""
    m = _models()
    if request.param == "postgresql":
        if not PG_URL:
            pytest.skip("TEST_PG_URL is not set")
        engine = request.getfixturevalue("pg_schema")("jn_repo")
        m.Base.metadata.create_all(engine)
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}",
                               connect_args={"check_same_thread": False, "timeout": 15})
        stashed = [(c, c.server_default) for t in m.Base.metadata.tables.values()
                   for c in t.columns if c.server_default is not None]
        for column, _ in stashed:
            column.server_default = None
        try:
            m.Base.metadata.create_all(engine)
        finally:
            for column, default in stashed:
                column.server_default = default
    factory = sessionmaker(bind=engine)
    with mt.unscoped(), factory() as session:
        owner = m.Account(name="Owner", role="owner", color=m.ACCOUNT_COLORS[0])
        session.add(owner)
        session.commit()
        owner_id = owner.id
    mt.remember_owner(engine, owner_id)
    yield factory, engine, owner_id
    engine.dispose()


def _race(shared_db, table, call):
    """Run `call` in two threads that reach the INSERT together. A repo that serializes the
    callers with a lock does not reach the barrier two times: the barrier then times out."""
    factory, engine, owner_id = shared_db
    barrier = threading.Barrier(2)
    waited = threading.local()

    def meet(conn, cursor, statement, *args):
        if statement.startswith(f"INSERT INTO {table} ") and not getattr(waited, "done", False):
            waited.done = True
            try:
                barrier.wait(timeout=2)
            except threading.BrokenBarrierError:
                pass

    outcomes = []

    def run():
        try:
            with mt.use_account(owner_id), factory() as session:
                outcomes.append(call(session))
        except Exception as error:   # the test asserts on the type
            outcomes.append(error)

    event.listen(engine, "before_cursor_execute", meet)
    try:
        threads = [threading.Thread(target=run, daemon=True) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
    finally:
        event.remove(engine, "before_cursor_execute", meet)
    assert len(outcomes) == 2, "a caller did not finish"
    return outcomes


def test_two_concurrent_creations_give_one_package(shared_db):
    repo = _repo()
    factory, _, owner_id = shared_db
    with mt.use_account(owner_id), factory() as session:
        job_id = make_job(session).id

    def create(session):
        package, created = repo.create_package(session, job_id=job_id, company="Example GmbH",
                                               title="Developer")
        return package.id, created

    outcomes = _race(shared_db, "application_packages", create)

    assert not [o for o in outcomes if isinstance(o, Exception)], outcomes
    assert sorted(created for _, created in outcomes) == [False, True]
    assert outcomes[0][0] == outcomes[1][0]


def test_two_concurrent_approvals_give_one_submission_and_a_domain_error(shared_db):
    repo = _repo()
    factory, _, owner_id = shared_db
    with mt.use_account(owner_id), factory() as session:
        _, package, snapshot = _ready(session)
        package_id, snapshot_id = package.id, snapshot.id

    outcomes = _race(shared_db, "submissions",
                     lambda s: repo.enqueue_submission(s, package_id, snapshot_id).id)

    errors = [o for o in outcomes if isinstance(o, Exception)]
    winners = [o for o in outcomes if not isinstance(o, Exception)]
    assert [type(e) for e in errors] == [repo.SubmissionExists], outcomes
    assert errors[0].submission_id == winners[0]
    m = _models()
    with mt.use_account(owner_id), factory() as session:
        assert session.query(m.Submission).count() == 1
        assert session.get(m.ApplicationPackage, package_id).status == "approved"


def test_two_concurrent_approvals_with_a_role_confirmation(shared_db):
    repo, m = _repo(), _models()
    factory, _, owner_id = shared_db
    with mt.use_account(owner_id), factory() as session:
        _, package, snapshot = _ready(session)
        package_id, snapshot_id = package.id, snapshot.id

    outcomes = _race(shared_db, "role_confirmations", lambda s: repo.enqueue_submission(
        s, package_id, snapshot_id, rows=[m.RoleConfirmation(package_id=package_id)]).id)

    assert sorted(isinstance(o, Exception) for o in outcomes) == [False, True], outcomes
    assert [type(o) for o in outcomes if isinstance(o, Exception)] == [repo.SubmissionExists]


def test_a_cancel_and_the_start_of_the_worker_have_one_winner(shared_db):
    """Each caller reads the row before the other one writes it. Only a row lock helps."""
    repo = _repo()
    factory, engine, owner_id = shared_db
    if engine.dialect.name != "postgresql":
        pytest.skip("SQLite has no row locks")
    for _ in range(15):
        with mt.use_account(owner_id), factory() as session:
            _, package, submission = _queued(session)
            package_id, submission_id = package.id, submission.id
        start, outcomes = threading.Barrier(2), []

        def run(call):
            with mt.use_account(owner_id), factory() as session:
                repo.get_submission(session, submission_id)   # an old row in the session
                start.wait(timeout=10)
                try:
                    call(session)
                    outcomes.append(None)
                except repo.InvalidState as error:
                    outcomes.append(error)

        calls = (lambda s: repo.cancel_submission(s, submission_id),
                 lambda s: repo.advance_submission(s, submission_id, "running"))
        threads = [threading.Thread(target=run, args=(call,), daemon=True) for call in calls]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        assert sum(o is None for o in outcomes) == 1 and len(outcomes) == 2
        with mt.use_account(owner_id), factory() as session:
            states = (session.get(_models().Submission, submission_id).status,
                      session.get(_models().ApplicationPackage, package_id).status)
        assert states in (("cancelled", "ready"), ("running", "approved"))
