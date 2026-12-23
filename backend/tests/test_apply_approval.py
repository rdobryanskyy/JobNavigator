"""Approval of an Application and the queue (T17, AC-02 to AC-06, AC-17, AC-18, AC-23).

The contract of backend/apply/approval.py that these tests use:

  await approve(db, package_id, *, snapshot_sha256, different_company_entry_ids=(),
                different_role_from=(), now=None, check_link=None) -> Submission
      Queues the newest copy of the package in the mode `approval` and commits.
      `different_role_from` holds {"package_id": UUID} or {"application_id": UUID}.
  await check_package(db, package_id, *, now=None, check_link=None) -> list of reasons
      The same checks for Unattended Mode (T24). Each reason has `.code` and `.details`.
      [] means that nothing stops the sending. It saves nothing and queues nothing.
  ApprovalError(Exception) with `.code` (a code of approveApplication) and `.details`.

`check_link(url) -> (state, reason)` is the check of still_open.py. None means
still_open.check_link. A row of another account raises repo.NotFound.

The race tests use two threads on a SQLite file, and also on PostgreSQL when TEST_PG_URL is set.
"""
import asyncio
import importlib
import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from backend.accounts import context as mt
from backend.apply import answers, repo, repo_settings
from backend.scraper._shared import still_open
from backend.tests.apply_fixtures import (
    make_job,
    make_package,
    make_snapshot,
    make_submission,
    make_verified_answer,
)
from backend.tests.test_apply_models_settings import pg_schema  # noqa: F401 (fixture)
from backend.tests.test_apply_repo import _race, shared_db  # noqa: F401 (fixture)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def _approval():
    return importlib.import_module("backend.apply.approval")


def _models():
    return importlib.import_module("backend.models.db")


class Link:
    """Stands for still_open.check_link: no request to a real site."""

    def __init__(self, state=still_open.OPEN, during=None):
        self.state, self.during, self.urls = state, during, []

    async def __call__(self, url, fetch=None):
        self.urls.append(url)
        if self.during:
            self.during()
        return self.state, "test"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    async def fetch(*args, **kwargs):
        raise AssertionError("A test must not contact a site")

    monkeypatch.setattr(still_open, "_fetch", fetch)
    monkeypatch.setattr(still_open, "check_link", Link())


# ── Data ─────────────────────────────────────────────────────────────────────

def _answer(question_id, value, source, verified_answer_id=None, required=True, kind=None):
    return {"question_id": question_id, "text": f"Question {question_id}?", "required": required,
            "options": [], "kind": kind, "country": None, "value": value, "source": source,
            "verified_answer_id": verified_answer_id}


def _fact(fact_id, source, source_ref, text="Test fact"):
    return {"fact_id": fact_id, "text": text, "document": "cv", "source": source,
            "source_ref": source_ref}


def _employer_known(db):
    repo_settings.set_no_current_employer(db)
    db.commit()


def _ready(db, *, job=None, employer=True, snapshot=None, **package):
    """A complete `ready` package with its copy. The draft and the copy have the same content."""
    if employer:
        _employer_known(db)
    job = job or make_job(db)
    content = {name: package[name] for name in ("answers", "consents", "facts") if name in package}
    row = make_package(db, job, **{"form_url": "https://jobs.example.test/apply", **package})
    copy = make_snapshot(db, row, **{**content, **(snapshot or {})})
    return SimpleNamespace(job=job, package=row, snapshot=copy, id=row.id, sha=copy.sha256)


async def _approve(db, ready, **kw):
    values = {"snapshot_sha256": ready.sha, "now": NOW, "check_link": Link()}
    return await _approval().approve(db, ready.id, **{**values, **kw})


async def _check(db, ready, **kw):
    values = {"now": NOW, "check_link": Link()}
    reasons = await _approval().check_package(db, ready.id, **{**values, **kw})
    return {reason.code: reason.details for reason in reasons}


def _rows(db, model_name):
    """The committed rows only: the test database has one connection for all sessions."""
    db.rollback()
    return db.query(getattr(_models(), model_name)).all()


def _nothing_saved(db):
    for name in ("Submission", "CompanyConfirmation", "RoleConfirmation"):
        assert not _rows(db, name), name


async def _refused(db, ready, code, **kw):
    """The Approval gives `code`. No Submission and no confirmation stays."""
    error_type = _approval().ApprovalError
    status = ready.package.status
    with pytest.raises(error_type) as caught:
        await _approve(db, ready, **kw)
    assert caught.value.code == code, caught.value.details
    _nothing_saved(db)
    assert repo.get_package(db, ready.id).status == status
    return caught.value


def _ids(entries):
    return {str(entry["id"]) for entry in entries}


def _previous(db, *, company="Example GmbH", title="Backend Developer (m/w/d)",
              age=30 * DAY, **kw):
    """A sent package of an earlier vacancy."""
    return make_package(db, make_job(db, company=company, title=title), company=company,
                        title=title, status="submitted", submitted_at=NOW - age,
                        submitted_via="manual", **kw)


def _tracker_row(db, job, *, age=30 * DAY):
    row = _models().Application(job_id=job.id, status="applied", applied_at=NOW - age)
    db.add(row)
    db.commit()
    return row


# ── A successful Approval (AC-03) ────────────────────────────────────────────

async def test_an_approval_queues_one_submission_with_the_seen_hash(test_db):
    permit = make_verified_answer(test_db, confirmed_at=NOW - DAY)
    skill = make_verified_answer(test_db, kind="fact", country=None, value="Test fact",
                                 confirmed_at=NOW - DAY)
    ready = _ready(
        test_db,
        answers=[_answer("q1", "yes", "verified_answer", str(permit.id), kind="work_permit"),
                 _answer("q2", "A draft of the model", "model_draft"),
                 _answer("q3", None, None, required=False)],
        facts=[_fact("f1", "master_cv", "experience[0].bullets[0]"),
               _fact("f2", "verified_answer", str(skill.id))],
        consents=[{"consent_id": "c1", "text": "Talent pool", "required": False,
                   "accepted": False}])
    link = Link()

    submission = await _approve(test_db, ready, check_link=link)

    (row,) = _rows(test_db, "Submission")
    assert row.id == submission.id
    assert (row.package_id, row.snapshot_id, row.snapshot_sha256) == (
        ready.id, ready.snapshot.id, ready.sha)
    assert (row.mode, row.status) == ("approval", "queued")
    assert row.approved_at.replace(tzinfo=UTC) == NOW
    assert repo.get_package(test_db, ready.id).status == "approved"
    assert link.urls and set(link.urls) <= {ready.job.url, ready.snapshot.form_url}


async def test_a_stopped_sending_does_not_stop_the_approval(test_db):
    ready = _ready(test_db)
    repo_settings.save_settings(test_db, sending_stopped_at=NOW)
    test_db.commit()

    assert (await _approve(test_db, ready)).status == "queued"


async def test_an_unknown_employer_can_get_an_approval(test_db):
    repo_settings.add_blocklist_entry(test_db, name="Other Works", kind="other")
    ready = _ready(test_db, company=None, company_key=None)

    assert (await _approve(test_db, ready)).status == "queued"


# ── apply.snapshot_outdated (AC-05) ──────────────────────────────────────────

async def test_a_wrong_hash_is_outdated(test_db):
    ready = _ready(test_db)

    await _refused(test_db, ready, "apply.snapshot_outdated", snapshot_sha256="0" * 64)


async def test_the_hash_of_an_older_copy_is_outdated(test_db):
    ready = _ready(test_db)
    make_snapshot(test_db, ready.package, version=2, job_text="other text")

    await _refused(test_db, ready, "apply.snapshot_outdated")


async def test_a_copy_that_does_not_agree_with_its_hash_is_outdated(test_db):
    ready = _ready(test_db, snapshot={"sha256": "a" * 64})   # verify_snapshot is False

    await _refused(test_db, ready, "apply.snapshot_outdated")


async def test_a_new_copy_during_the_vacancy_check_is_outdated(test_db):
    ready = _ready(test_db)

    def prepare_again():
        make_snapshot(test_db, ready.package, version=2, job_text="other text")

    await _refused(test_db, ready, "apply.snapshot_outdated",
                   check_link=Link(during=prepare_again))


async def test_a_new_copy_after_the_checks_is_outdated(test_db, monkeypatch):
    """`create_snapshot` deletes an older copy that has no Submission."""
    approval, ready = _approval(), _ready(test_db)
    checks = approval._findings

    def then_new_copy(db, *args, **kw):
        found = checks(db, *args, **kw)
        db.delete(ready.snapshot)
        db.commit()
        return found

    monkeypatch.setattr(approval, "_findings", then_new_copy)

    await _refused(test_db, ready, "apply.snapshot_outdated")


async def test_a_copy_of_a_removed_answer_needs_a_new_copy(test_db):
    """The cancelled Submission says that the copy has a removed answer."""
    ready = _ready(test_db)
    make_submission(test_db, ready.package, ready.snapshot, status="cancelled",
                    reason_code="answer_removed", finished_at=NOW - DAY)

    with pytest.raises(_approval().ApprovalError) as caught:
        await _approve(test_db, ready)
    assert caught.value.code == "apply.snapshot_outdated"
    assert [row.status for row in _rows(test_db, "Submission")] == ["cancelled"]

    copy = make_snapshot(test_db, ready.package, version=2, job_text="other text")
    assert (await _approve(test_db, ready, snapshot_sha256=copy.sha256)).snapshot_id == copy.id


@pytest.mark.parametrize("change", ["remove", "change"])
async def test_a_copy_with_an_old_verified_answer_is_not_approved(test_db, change):
    permit = make_verified_answer(test_db, confirmed_at=NOW - DAY)
    draft = [_answer("q1", "yes", "verified_answer", str(permit.id), kind="work_permit")]
    ready = _ready(test_db, answers=draft)
    if change == "remove":
        answers.remove_answer(test_db, permit.id)
    else:
        answers.change_answer(test_db, permit.id, "no")
    package = repo.get_package(test_db, ready.id)   # the Job Seeker answered again
    package.status, package.reason_code, package.open_items = "ready", None, []
    package.answers = [_answer("q1", "no", "job_seeker", kind="work_permit")]
    test_db.commit()
    ready.package = package

    with pytest.raises(_approval().ApprovalError) as caught:
        await _approve(test_db, ready)

    assert caught.value.code in {"apply.snapshot_outdated", "apply.incomplete"}
    _nothing_saved(test_db)


async def test_the_same_copy_can_get_an_approval_again_after_it_expired(test_db):
    ready = _ready(test_db)
    make_submission(test_db, ready.package, ready.snapshot, status="cancelled",
                    reason_code="approval_expired", finished_at=NOW - DAY)

    assert (await _approve(test_db, ready)).status == "queued"


# ── apply.invalid_state, submission_exists, already_applied ──────────────────

@pytest.mark.parametrize("status", ["preparing", "paused", "handoff", "withdrawn", "closed"])
async def test_a_state_without_approval_is_invalid(test_db, status):
    ready = _ready(test_db, status=status)

    error = await _refused(test_db, ready, "apply.invalid_state")

    assert error.details["status"] == status


@pytest.mark.parametrize("submission, package", [
    ("queued", "approved"), ("running", "approved"), ("clicking", "approved"),
    ("unconfirmed", "unconfirmed"), ("confirmed", "submitted")])
async def test_a_live_submission_stops_a_second_one(test_db, submission, package):
    extra = {"submitted_at": NOW - DAY} if package == "submitted" else {}
    ready = _ready(test_db, status=package, **extra)
    live = make_submission(test_db, ready.package, ready.snapshot, status=submission,
                           finished_at=NOW - DAY)

    with pytest.raises(_approval().ApprovalError) as caught:
        await _approve(test_db, ready)

    assert caught.value.code == "apply.submission_exists"
    assert str(caught.value.details["submission_id"]) == str(live.id)
    assert [row.id for row in _rows(test_db, "Submission")] == [live.id]


async def test_two_equal_approvals_one_after_the_other_give_one_submission(test_db):
    ready = _ready(test_db)
    first = await _approve(test_db, ready)

    with pytest.raises(_approval().ApprovalError) as caught:
        await _approve(test_db, ready)

    assert caught.value.code == "apply.submission_exists"
    assert str(caught.value.details["submission_id"]) == str(first.id)
    assert len(_rows(test_db, "Submission")) == 1


async def test_a_tracker_row_of_the_same_vacancy_is_already_applied(test_db):
    ready = _ready(test_db)
    _tracker_row(test_db, ready.job, age=400 * DAY)   # no time limit for one vacancy

    await _refused(test_db, ready, "apply.already_applied")


@pytest.mark.parametrize("applied", ["original", "duplicate"])
async def test_a_merged_vacancy_is_already_applied(test_db, applied):
    """A confirmation "a different role" does not help for one vacancy."""
    original = make_job(test_db)
    duplicate = make_job(test_db, duplicate_of=original.id, status="duplicate")
    pair = (original, duplicate) if applied == "original" else (duplicate, original)
    row = _tracker_row(test_db, pair[0])
    ready = _ready(test_db, job=pair[1])

    await _refused(test_db, ready, "apply.already_applied",
                   different_role_from=[{"application_id": row.id}])


@pytest.mark.parametrize("status", ["approved", "submitted", "unconfirmed"])
@pytest.mark.parametrize("first", ["original", "duplicate"])
async def test_an_application_of_a_merged_vacancy_stops_the_second_one(test_db, first, status):
    """Also while the first one waits in the queue."""
    original = make_job(test_db)
    duplicate = make_job(test_db, duplicate_of=original.id, status="duplicate")
    pair = (original, duplicate) if first == "original" else (duplicate, original)
    earlier = make_package(test_db, pair[0], status=status, submitted_at=(
        NOW - DAY if status == "submitted" else None))
    ready = _ready(test_db, job=pair[1])

    await _refused(test_db, ready, "apply.already_applied",
                   different_role_from=[{"package_id": earlier.id}])


# ── apply.incomplete (AC-04) and apply.fact_without_source (AC-02) ───────────

@pytest.mark.parametrize("kind, ref_id", [
    ("answer_missing", "q1"), ("answer_to_confirm", "q1"), ("answer_expired", "q1"),
    ("document_missing", "cover_letter")])
async def test_an_open_item_makes_the_application_incomplete(test_db, kind, ref_id):
    items = [{"kind": kind, "ref_id": ref_id, "suggested_answer": None},
             {"kind": "answer_missing", "ref_id": "q9", "suggested_answer": None}]
    ready = _ready(test_db, status="needs_input", open_items=items)

    error = await _refused(test_db, ready, "apply.incomplete")

    named = {(item["kind"], item["ref_id"]) for item in error.details["open_items"]}
    assert named == {(kind, ref_id), ("answer_missing", "q9")}


@pytest.mark.parametrize("value", [None, "", " "])
async def test_a_required_question_without_a_value_is_incomplete(test_db, value):
    ready = _ready(test_db, answers=[_answer("q1", value, value and "job_seeker")])

    error = await _refused(test_db, ready, "apply.incomplete")

    assert [item["ref_id"] for item in error.details["open_items"]] == ["q1"]


async def test_a_mandatory_upload_has_its_document_in_the_copy(test_db):
    """A file question has no value: the PDF of the copy is its answer."""
    ready = _ready(test_db, answers=[_answer("resume", None, None),
                                     _answer("cover_letter", None, None)],
                   snapshot={"cv_pdf": b"%PDF-cv", "cover_letter_pdf": b"%PDF-letter"})

    assert (await _approve(test_db, ready)).status == "queued"


async def test_a_mandatory_upload_without_its_document_is_incomplete(test_db):
    ready = _ready(test_db, answers=[_answer("resume", None, None),
                                     _answer("cover_letter", None, None)],
                   snapshot={"cv_pdf": b"%PDF-cv", "cover_letter_pdf": None})

    error = await _refused(test_db, ready, "apply.incomplete")

    assert error.details["open_items"] == [{"kind": "document_missing", "ref_id": "cover_letter"}]


async def test_an_expired_answer_in_the_copy_is_incomplete(test_db):
    salary = make_verified_answer(test_db, kind="salary", country=None, value="60000",
                                  confirmed_at=NOW - 91 * DAY)
    ready = _ready(test_db, answers=[
        _answer("q3", "60000", "verified_answer", str(salary.id), kind="salary")])

    error = await _refused(test_db, ready, "apply.incomplete")

    assert [(item["kind"], item["ref_id"]) for item in error.details["open_items"]] == [
        ("answer_expired", "q3")]


async def test_a_fact_without_a_source_is_named(test_db):
    ready = _ready(test_db, facts=[_fact("f1", "master_cv", "summary"),
                                   _fact("f7", None, None, text="Led 40 people")])

    error = await _refused(test_db, ready, "apply.fact_without_source")

    assert [(f["fact_id"], f["text"]) for f in error.details["facts"]] == [
        ("f7", "Led 40 people")]


# ── apply.current_employer_missing (AC-18) ───────────────────────────────────

async def test_an_approval_needs_the_current_employer(test_db):
    ready = _ready(test_db, employer=False)

    await _refused(test_db, ready, "apply.current_employer_missing")


async def test_a_named_current_employer_is_enough(test_db):
    repo_settings.set_current_employer(test_db, "Other Works")
    test_db.commit()
    ready = _ready(test_db, employer=False)

    assert (await _approve(test_db, ready)).status == "queued"


# ── apply.vacancy_closed (AC-06) ─────────────────────────────────────────────

async def test_a_closed_vacancy_is_not_approved(test_db):
    ready = _ready(test_db)

    await _refused(test_db, ready, "apply.vacancy_closed", check_link=Link(still_open.CLOSED))


async def test_an_unknown_state_of_the_vacancy_is_not_closed(test_db):
    ready = _ready(test_db)

    assert (await _approve(test_db, ready, check_link=Link(still_open.UNKNOWN))).status == "queued"


@pytest.mark.parametrize("closed_url, refused", [
    ("https://jobs.example.test/apply", True), ("https://www.stepstone.de/jobs/1", False)])
async def test_only_the_employer_form_tells_that_the_vacancy_is_closed(
        test_db, closed_url, refused):
    """The page on the job board can close earlier or later than the form (AC-37)."""
    ready = _ready(test_db, job=make_job(test_db, url="https://www.stepstone.de/jobs/1"),
                   form_source="pasted")
    asked = []

    async def check_link(url, fetch=None):
        asked.append(url)
        return (still_open.CLOSED if url == closed_url else still_open.OPEN), "test"

    if refused:
        await _refused(test_db, ready, "apply.vacancy_closed", check_link=check_link)
    else:
        assert (await _approve(test_db, ready, check_link=check_link)).status == "queued"
    assert asked == ["https://jobs.example.test/apply"]


async def test_the_default_check_is_still_open(test_db, monkeypatch):
    link = Link(still_open.CLOSED)
    monkeypatch.setattr(still_open, "check_link", link)
    ready = _ready(test_db)

    await _refused(test_db, ready, "apply.vacancy_closed", check_link=None)

    assert link.urls


# ── apply.blocklist_match and apply.company_similar (AC-17) ──────────────────

@pytest.mark.parametrize("kind", ["current_employer", "related", "other"])
async def test_an_exact_blocklist_match_cannot_be_confirmed(test_db, kind):
    if kind == "current_employer":
        repo_settings.set_current_employer(test_db, "Example Deutschland AG")
    else:
        repo_settings.set_no_current_employer(test_db)
        repo_settings.add_blocklist_entry(test_db, name="Example Deutschland AG", kind=kind)
    (entry,) = repo_settings.list_blocklist(test_db)
    repo_settings.confirm_different_company(test_db, entry.id, "Example GmbH")
    test_db.commit()
    ready = _ready(test_db, employer=False)
    error_type = _approval().ApprovalError

    with pytest.raises(error_type) as caught:
        await _approve(test_db, ready, different_company_entry_ids=[entry.id])

    assert caught.value.code == "apply.blocklist_match"
    assert _ids(caught.value.details["entries"]) == {str(entry.id)}
    assert [e["name"] for e in caught.value.details["entries"]] == ["Example Deutschland AG"]
    assert not _rows(test_db, "Submission")


def _similar_entries(db):
    """Two entries that are similar to `Example GmbH`."""
    rows = [repo_settings.add_blocklist_entry(db, name=name, kind="other")
            for name in ("Examplo GmbH", "Examples AG")]
    db.commit()
    return [row.id for row in rows]


async def test_a_similar_company_needs_a_confirmation(test_db):
    first, second = _similar_entries(test_db)
    ready = _ready(test_db)

    error = await _refused(test_db, ready, "apply.company_similar")

    assert _ids(error.details["entries"]) == {str(first), str(second)}


async def test_one_confirmation_of_two_saves_nothing(test_db):
    first, second = _similar_entries(test_db)
    ready = _ready(test_db)

    error = await _refused(test_db, ready, "apply.company_similar",
                           different_company_entry_ids=[first])

    assert str(second) in _ids(error.details["entries"])


async def test_the_confirmation_is_saved_with_the_submission(test_db):
    entries = _similar_entries(test_db)
    ready = _ready(test_db)

    await _approve(test_db, ready, different_company_entry_ids=entries)

    assert len(_rows(test_db, "Submission")) == 1
    saved = _rows(test_db, "CompanyConfirmation")
    assert {(row.blocklist_entry_id, row.company_key) for row in saved} == {
        (entry, "example") for entry in entries}


async def test_a_saved_company_confirmation_is_enough(test_db):
    for entry in _similar_entries(test_db):
        repo_settings.confirm_different_company(test_db, entry, "Example GmbH")
    test_db.commit()
    ready = _ready(test_db)

    assert (await _approve(test_db, ready)).status == "queued"


# ── apply.role_similar (AC-23) ───────────────────────────────────────────────

async def test_a_similar_role_needs_a_confirmation(test_db):
    previous = _previous(test_db)
    ready = _ready(test_db)

    error = await _refused(test_db, ready, "apply.role_similar")

    (found,) = error.details["previous"]
    assert str(found["package_id"]) == str(previous.id)
    assert found["application_id"] is None
    assert found["title"] == "Backend Developer (m/w/d)"
    assert found["submitted_at"]


async def test_a_similar_role_in_the_queue_needs_a_confirmation(test_db):
    """Two Approvals before the first sending are also two applications for one role."""
    earlier = make_package(test_db, make_job(test_db), status="approved")
    ready = _ready(test_db)

    error = await _refused(test_db, ready, "apply.role_similar")

    assert error.details["previous"] == [{
        "package_id": str(earlier.id), "application_id": None, "title": earlier.title,
        "submitted_at": None}]
    confirmed = await _approve(test_db, ready, different_role_from=[{"package_id": earlier.id}])
    assert confirmed.status == "queued"


async def test_the_role_confirmations_are_saved_with_the_submission(test_db):
    """One earlier package and one old tracker row: each gets its own column."""
    previous = _previous(test_db)
    old = _tracker_row(test_db, make_job(test_db), age=40 * DAY)
    ready = _ready(test_db)

    await _approve(test_db, ready, different_role_from=[
        {"package_id": previous.id}, {"application_id": old.id}])

    assert len(_rows(test_db, "Submission")) == 1
    saved = _rows(test_db, "RoleConfirmation")
    assert {(r.package_id, r.previous_package_id, r.previous_application_id) for r in saved} == {
        (ready.id, previous.id, None), (ready.id, None, old.id)}


async def test_one_role_confirmation_of_two_saves_nothing(test_db):
    first, _ = _previous(test_db), _previous(test_db, age=60 * DAY)
    ready = _ready(test_db)

    await _refused(test_db, ready, "apply.role_similar",
                   different_role_from=[{"package_id": first.id}])


async def test_an_application_older_than_180_days_does_not_count(test_db):
    _previous(test_db, age=181 * DAY)
    ready = _ready(test_db)

    assert (await _approve(test_db, ready)).status == "queued"


# ── One transaction ──────────────────────────────────────────────────────────

def _both_findings(db):
    """(ready, arguments that confirm a similar company and a similar role)."""
    entries = _similar_entries(db)
    previous = _previous(db)
    ready = _ready(db)
    return ready, {"different_company_entry_ids": entries,
                   "different_role_from": [{"package_id": previous.id}]}


async def test_a_failed_submission_leaves_no_confirmation(test_db):
    ready, confirmed = _both_findings(test_db)
    model = _models().Submission

    def fail(*args):
        raise RuntimeError("The insert of the Submission failed")

    event.listen(model, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="insert of the Submission"):
            await _approve(test_db, ready, **confirmed)
    finally:
        event.remove(model, "before_insert", fail)

    _nothing_saved(test_db)
    assert repo.get_package(test_db, ready.id).status == "ready"


@pytest.mark.parametrize("missing", ["different_company_entry_ids", "different_role_from"])
async def test_a_confirmation_stays_only_with_its_submission(test_db, missing):
    ready, confirmed = _both_findings(test_db)
    code = {"different_company_entry_ids": "apply.company_similar",
            "different_role_from": "apply.role_similar"}[missing]

    await _refused(test_db, ready, code, **{**confirmed, missing: []})


async def test_a_closed_vacancy_saves_no_confirmation(test_db):
    ready, confirmed = _both_findings(test_db)

    await _refused(test_db, ready, "apply.vacancy_closed",
                   check_link=Link(still_open.CLOSED), **confirmed)


# ── The checks without an Approval (T24) ─────────────────────────────────────

async def test_the_check_of_a_good_package_gives_no_reason(test_db):
    ready = _ready(test_db)

    assert await _check(test_db, ready) == {}
    _nothing_saved(test_db)
    assert repo.get_package(test_db, ready.id).status == "ready"


async def test_the_check_returns_the_reasons_and_saves_nothing(test_db):
    _similar_entries(test_db)
    _previous(test_db)
    ready = _ready(test_db, employer=False, facts=[_fact("f7", None, None)])

    reasons = await _check(test_db, ready, check_link=Link(still_open.CLOSED))

    assert set(reasons) == {
        "apply.current_employer_missing", "apply.fact_without_source", "apply.company_similar",
        "apply.role_similar", "apply.vacancy_closed"}
    assert reasons["apply.role_similar"]["previous"]
    _nothing_saved(test_db)
    assert repo.get_package(test_db, ready.id).status == "ready"


async def test_the_check_reads_the_saved_confirmations(test_db):
    ready, confirmed = _both_findings(test_db)
    for entry in confirmed["different_company_entry_ids"]:
        repo_settings.confirm_different_company(test_db, entry, "Example GmbH")
    (role,) = confirmed["different_role_from"]
    test_db.add(_models().RoleConfirmation(package_id=ready.id,
                                           previous_package_id=role["package_id"]))
    test_db.commit()

    assert await _check(test_db, ready) == {}


# ── Another account and the logs ─────────────────────────────────────────────

@contextmanager
def _stranger():
    m = _models()
    with mt.unscoped(), m.SessionLocal() as session:
        other = m.Account(name="Other", role="member", color=m.ACCOUNT_COLORS[1])
        session.add(other)
        session.commit()
        other_id = other.id
    with mt.use_account(other_id), m.SessionLocal() as session:
        yield session


async def test_another_account_cannot_approve_or_check(test_db):
    ready = _ready(test_db)
    approval = _approval()

    with _stranger() as session:
        with pytest.raises(repo.NotFound):
            await _approve(session, ready)
        with pytest.raises(repo.NotFound):
            await approval.check_package(session, ready.id, now=NOW, check_link=Link())

    _nothing_saved(test_db)


async def test_the_logs_have_no_company_title_or_answer(test_db, caplog):
    caplog.set_level(logging.DEBUG, logger="jobnavigator")
    repo_settings.add_blocklist_entry(test_db, name="Zebrafirmo GmbH", kind="other")
    (entry,) = repo_settings.list_blocklist(test_db)
    ready = _ready(test_db, company="Zebrafirma GmbH", company_key="zebrafirma",
                   title="Quokka Engineer",
                   answers=[_answer("q1", "Wombatvalue", "job_seeker")])

    await _refused(test_db, ready, "apply.company_similar")
    await _approve(test_db, ready, different_company_entry_ids=[entry.id])

    for secret in ("Zebrafirm", "Quokka", "Wombatvalue"):
        assert secret not in caplog.text


# ── Two equal Approvals at the same time ─────────────────────────────────────

@pytest.mark.parametrize("confirm", [False, True], ids=["plain", "with-confirmation"])
def test_two_equal_approvals_at_the_same_time_give_one_submission(
        shared_db, confirm):  # noqa: F811
    approval = _approval()
    factory, _, owner_id = shared_db
    with mt.use_account(owner_id), factory() as session:
        confirmed = [{"package_id": _previous(session).id}] if confirm else []
        ready = _ready(session)
        package_id, sha = ready.id, ready.sha

    def approve(session):
        return asyncio.run(approval.approve(
            session, package_id, snapshot_sha256=sha, different_role_from=confirmed,
            now=NOW, check_link=Link())).id

    outcomes = _race(shared_db, "submissions", approve)

    errors = [o for o in outcomes if isinstance(o, Exception)]
    winners = [o for o in outcomes if not isinstance(o, Exception)]
    assert [type(e) for e in errors] == [approval.ApprovalError], outcomes
    assert errors[0].code == "apply.submission_exists"
    assert str(errors[0].details["submission_id"]) == str(winners[0])
    m = _models()
    with mt.use_account(owner_id), factory() as session:
        assert session.query(m.Submission).count() == 1
        assert session.query(m.RoleConfirmation).count() == len(confirmed)
