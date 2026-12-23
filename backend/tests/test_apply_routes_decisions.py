"""T28: the decisions of the Job Seeker about an Application.

approveApplication, withdrawApplication, markSubmittedManually, deleteApplicationCopies and
getSnapshotDocument of openapi.yaml, and the PIN and account rules of all seven operations.
answerQuestion and confirmFact are in test_apply_routes_decisions_answers.py.
AC-02, AC-03, AC-04, AC-05, AC-17, AC-18, AC-20, AC-22, AC-23, AC-26, AC-31, AC-33, AC-38.
No test contacts a site.
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.routing import APIRoute

from backend.apply import repo, repo_settings, snapshots
from backend.models.db import (
    Application, ApplicationPackage, CompanyConfirmation, CoverLetter, PackageSnapshot, Resume,
    RoleConfirmation, Submission, VerifiedAnswer,
)
from backend.scraper._shared import still_open
from backend.tests import apply_fixtures as fx
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    APPS, NOBODY, PIN, SUMMARY_FIELDS, browser, client, error, key, ok, owner, person, program,
    setup, started,
)
from backend.tests.test_apply_approval import (
    Link, _answer, _fact, _previous, _ready, _similar_entries,
)
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)
from backend.tests.test_apply_unlock import _refused, _unlock
from backend.tests.test_mt_auth import _set_pin

SNAPSHOTS = "/api/apply/snapshots"
OLD_HASH = "0" * 64
SUBMISSION_FIELDS = {"id", "package_id", "company", "title", "mode", "status", "attempt",
                     "reason_code", "approved_at", "approval_expires_at", "created_at",
                     "started_at", "clicked_at", "finished_at", "resolved_at", "marked_error_at"}


@pytest.fixture(autouse=True)
def link(monkeypatch):
    """The vacancy check of the Approval. It is open, if a test does not change `state`."""
    async def fetch(*args, **kwargs):
        raise AssertionError("A test must not contact a site")

    fake = Link()
    monkeypatch.setattr(still_open, "_fetch", fetch)
    monkeypatch.setattr(still_open, "check_link", fake)
    return fake


def _approve(c, package_id, sha, headers=None, **body):
    return c.post(f"{APPS}/{package_id}/approval", json={"snapshot_sha256": sha, **body},
                  headers=key() if headers is None else headers)


def _withdraw(c, package_id):
    return c.post(f"{APPS}/{package_id}/withdraw")


def _manual(c, package_id, **body):
    return c.post(f"{APPS}/{package_id}/manual-submission", json=body)


def _purge(c, package_id):
    return c.delete(f"{APPS}/{package_id}/copies")


def _pdf(c, snapshot_id, document="cv"):
    return c.get(f"{SNAPSHOTS}/{snapshot_id}/documents/{document}")


def _rows(db, model):
    db.rollback()
    return db.query(model).all()


def _status(db, package_id):
    db.rollback()
    return db.get(ApplicationPackage, package_id).status


def _nothing_approved(db):
    for model in (Submission, CompanyConfirmation, RoleConfirmation):
        assert not _rows(db, model), model.__name__


def _refused_approval(db, c, ready, status, code, **body):
    before = _status(db, ready.id)
    reply = error(_approve(c, ready.id, body.pop("sha", ready.sha), **body), status, code)
    _nothing_approved(db)
    assert _status(db, ready.id) == before
    return reply["details"]


# ── PIN and a person, for all seven operations (AC-33) ───────────────────────

OPERATIONS = {
    "approveApplication": ("POST", APPS + "/{package}/approval", {"snapshot_sha256": OLD_HASH}),
    "answerQuestion": ("POST", APPS + "/{package}/questions/q1/answer",
                       {"kind": "other", "value": "SECRET-ANSWER"}),
    "confirmFact": ("POST", APPS + "/{package}/facts/f1/confirmation", {"text": "Test fact"}),
    "withdrawApplication": ("POST", APPS + "/{package}/withdraw", None),
    "markSubmittedManually": ("POST", APPS + "/{package}/manual-submission", {}),
    "deleteApplicationCopies": ("DELETE", APPS + "/{package}/copies", None),
    "getSnapshotDocument": ("GET", SNAPSHOTS + "/{snapshot}/documents/cv", None),
}


def _send(c, operation, package_id, snapshot_id, headers=None):
    method, path, body = OPERATIONS[operation]
    kw = {} if body is None else {"json": body}
    return c.request(method, path.format(package=package_id, snapshot=snapshot_id),
                     headers={**key(), **(headers or {})}, **kw)


def _target(db, status):
    return _ready(db, status=status, answers=[_answer("q1", None, None)],
                  facts=[_fact("f1", None, None)])


def _stored(db):
    db.rollback()
    return ([(p.status, p.answers, p.facts, p.copies_purged_at)
             for p in db.query(ApplicationPackage).all()],
            [(s.id, s.sha256) for s in db.query(PackageSnapshot).all()],
            db.query(Submission).count(), db.query(VerifiedAnswer).count())


@pytest.mark.parametrize("operation", OPERATIONS)
def test_an_operation_needs_the_pin_and_a_person(browser, test_db, owner, operation):
    ready = _target(test_db, "handoff" if operation == "markSubmittedManually" else "ready")
    before = _stored(test_db)
    send = lambda **kw: _send(browser, operation, ready.id, ready.snapshot.id, **kw)

    _refused(send(), "apply.pin_not_set")
    _set_pin(test_db, owner, PIN)
    _refused(send(), "apply.pin_required")
    browser.cookies.set("jn_account", _unlock(browser, PIN).cookies["jn_account"])
    r = send(headers=program(owner.id))
    _refused(r, "apply.human_only")

    assert fx.PDF not in r.content and "Example GmbH" not in r.text
    assert _stored(test_db) == before


@pytest.mark.parametrize("operation", OPERATIONS)
def test_a_request_without_a_session_is_401(client, operation):
    # The middleware gives 401 also for a path without a route, thus the route must exist
    method, path, _body = OPERATIONS[operation]
    concrete = path.format(package=NOBODY, snapshot=NOBODY)
    assert any(method in route.methods and route.path_regex.match(concrete)
               for route in client.app.routes if isinstance(route, APIRoute)), "no route"
    client.headers.pop("X-API-Key", None)
    client.cookies.clear()

    assert _send(client, operation, NOBODY, NOBODY).status_code == 401


# ── Another account (AC-22) ──────────────────────────────────────────────────

@pytest.mark.parametrize("operation", OPERATIONS)
def test_a_row_of_another_account_does_not_exist(person, test_db, stranger, operation):
    with stranger() as other:
        ready = _target(other, "handoff")
        theirs = (str(ready.id), str(ready.snapshot.id))
    missing = ("apply.document_not_found" if operation == "getSnapshotDocument"
               else "apply.application_not_found")

    for package_id, snapshot_id in (theirs, (NOBODY, NOBODY), ("not-an-id", "not-an-id")):
        r = _send(person, operation, package_id, snapshot_id)
        error(r, 404, missing)
        assert "Example GmbH" not in r.text

    with stranger() as other:
        row = other.get(ApplicationPackage, uuid.UUID(theirs[0]))
        assert (row.status, row.copies_purged_at) == ("handoff", None)
        assert other.query(PackageSnapshot).count() == 1
        assert other.query(Submission).count() == 0


# ── approveApplication: 202 and Idempotency-Key (AC-03, AC-05) ───────────────

def test_an_approval_queues_the_seen_copy(person, test_db, link):
    ready = _ready(test_db)

    body = ok(_approve(person, ready.id, ready.sha, different_company_entry_ids=[],
                       different_role_from=[]), 202)

    assert set(body) == SUBMISSION_FIELDS
    assert (body["package_id"], body["mode"], body["status"], body["attempt"]) == (
        str(ready.id), "approval", "queued", 0)
    assert (body["company"], body["title"]) == ("Example GmbH", "Backend Developer")
    lifetime = (datetime.fromisoformat(body["approval_expires_at"])
                - datetime.fromisoformat(body["approved_at"]))
    assert lifetime == timedelta(hours=72)
    (row,) = _rows(test_db, Submission)
    assert (str(row.id), row.snapshot_sha256) == (body["id"], ready.sha)
    assert _status(test_db, ready.id) == "approved"
    assert link.urls == ["https://jobs.example.test/apply"]


def test_a_repeated_key_gives_the_first_reply(person, test_db, link):
    ready, headers = _ready(test_db), key()

    first = ok(_approve(person, ready.id, ready.sha, headers), 202)
    second = ok(_approve(person, ready.id, ready.sha, headers), 202)

    assert second == first and len(link.urls) == 1
    assert len(_rows(test_db, Submission)) == 1


def test_a_repeated_key_still_needs_the_pin(person, test_db):
    ready, headers = _ready(test_db), key()
    ok(_approve(person, ready.id, ready.sha, headers), 202)
    person.cookies.delete("jn_account")

    error(_approve(person, ready.id, ready.sha, headers), 403, "apply.pin_required")


def test_a_key_of_another_request_is_refused(person, test_db):
    ready, headers = _ready(test_db), key()
    other = _ready(test_db, employer=False)
    ok(_approve(person, ready.id, ready.sha, headers), 202)

    for package_id, sha in ((ready.id, OLD_HASH), (other.id, other.sha)):
        error(_approve(person, package_id, sha, headers), 422, "apply.invalid_value",
              {"field": "Idempotency-Key"})

    assert len(_rows(test_db, Submission)) == 1


@pytest.mark.parametrize("headers", [{}, {"Idempotency-Key": "not-a-uuid"}],
                         ids=["absent", "wrong"])
def test_an_approval_needs_a_valid_key(person, test_db, headers):
    ready = _ready(test_db)

    error(_approve(person, ready.id, ready.sha, headers), 422, "apply.invalid_value")
    _nothing_approved(test_db)


@pytest.mark.parametrize("body", [
    {}, {"snapshot_sha256": None}, {"snapshot_sha256": OLD_HASH, "force": True},
    {"snapshot_sha256": OLD_HASH, "different_company_entry_ids": ["x"]},
    {"snapshot_sha256": OLD_HASH, "different_role_from": [{}]},
    {"snapshot_sha256": OLD_HASH,
     "different_role_from": [{"package_id": NOBODY, "application_id": NOBODY}]}])
def test_a_wrong_approval_body_is_invalid(person, test_db, body):
    ready = _ready(test_db)

    error(person.post(f"{APPS}/{ready.id}/approval", json=body, headers=key()), 422,
          "apply.invalid_value")
    _nothing_approved(test_db)


# ── approveApplication: 409 ──────────────────────────────────────────────────

def test_another_hash_is_outdated(person, test_db):
    ready = _ready(test_db)

    _refused_approval(test_db, person, ready, 409, "apply.snapshot_outdated", sha=OLD_HASH)


@pytest.mark.parametrize("status", ["preparing", "paused", "submitted", "unconfirmed",
                                    "handoff", "closed", "withdrawn"])
def test_this_state_gets_no_approval(person, test_db, status):
    ready = _ready(test_db, status=status)

    details = _refused_approval(test_db, person, ready, 409, "apply.invalid_state")

    assert details == {"status": status}


def test_a_closed_vacancy_gets_no_approval(person, test_db, link):
    ready = _ready(test_db)
    link.state = still_open.CLOSED

    _refused_approval(test_db, person, ready, 409, "apply.vacancy_closed")


def test_a_second_approval_names_the_submission(person, test_db):
    ready = _ready(test_db)
    first = ok(_approve(person, ready.id, ready.sha), 202)

    error(_approve(person, ready.id, ready.sha), 409, "apply.submission_exists",
          {"submission_id": first["id"]})
    assert len(_rows(test_db, Submission)) == 1


def test_a_vacancy_with_an_application_is_already_applied(person, test_db):
    ready = _ready(test_db)
    test_db.add(Application(job_id=ready.job.id, status="applied"))
    test_db.commit()

    _refused_approval(test_db, person, ready, 409, "apply.already_applied")


def test_an_exact_blocklist_match_is_shown(person, test_db):
    repo_settings.set_no_current_employer(test_db)
    entry = repo_settings.add_blocklist_entry(test_db, name="Example GmbH", kind="other").id
    test_db.commit()
    ready = _ready(test_db, employer=False)

    details = _refused_approval(test_db, person, ready, 409, "apply.blocklist_match",
                                different_company_entry_ids=[str(entry)])

    assert details == {"entries": [{"id": str(entry), "name": "Example GmbH"}]}


def test_a_similar_company_is_approved_after_the_confirmation(person, test_db):
    ids = [str(i) for i in _similar_entries(test_db)]
    ready = _ready(test_db)

    details = _refused_approval(test_db, person, ready, 409, "apply.company_similar")
    assert {e["id"] for e in details["entries"]} == set(ids)
    assert {e["name"] for e in details["entries"]} == {"Examplo GmbH", "Examples AG"}

    ok(_approve(person, ready.id, ready.sha, different_company_entry_ids=ids), 202)
    assert {str(r.blocklist_entry_id) for r in _rows(test_db, CompanyConfirmation)} == set(ids)


def _recent(test_db):
    """A similar role that was sent 30 days ago."""
    earlier = _previous(test_db)
    earlier.submitted_at = datetime.now(timezone.utc) - timedelta(days=30)
    test_db.commit()
    return str(earlier.id)


def test_a_similar_role_is_approved_after_the_confirmation(person, test_db):
    earlier = _recent(test_db)
    ready = _ready(test_db)

    details = _refused_approval(test_db, person, ready, 409, "apply.role_similar")
    (previous,) = details["previous"]
    assert set(previous) == {"package_id", "application_id", "title", "submitted_at"}
    assert (previous["package_id"], previous["title"]) == (earlier, "Backend Developer (m/w/d)")

    ok(_approve(person, ready.id, ready.sha,
                different_role_from=[{"package_id": earlier}]), 202)
    (row,) = _rows(test_db, RoleConfirmation)
    assert str(row.previous_package_id) == earlier


def test_a_similar_role_of_the_tracker_can_be_confirmed(person, test_db):
    job = fx.make_job(test_db, title="Backend Developer (m/w/d)")
    row = Application(job_id=job.id, status="applied",
                      applied_at=datetime.now(timezone.utc) - timedelta(days=30))
    test_db.add(row)
    test_db.commit()
    row_id = str(row.id)
    ready = _ready(test_db)

    details = _refused_approval(test_db, person, ready, 409, "apply.role_similar")
    assert [p["application_id"] for p in details["previous"]] == [row_id]

    ok(_approve(person, ready.id, ready.sha,
                different_role_from=[{"application_id": row_id}]), 202)


# ── approveApplication: 422 (AC-02, AC-04, AC-18) ────────────────────────────

def test_an_incomplete_application_names_each_open_item(person, test_db):
    ready = _ready(test_db, status="needs_input", answers=[_answer("q1", None, None)],
                   open_items=[{"kind": "answer_missing", "ref_id": "q1",
                                "suggested_answer": None}])

    details = _refused_approval(test_db, person, ready, 422, "apply.incomplete")

    assert details == {"open_items": [{"kind": "answer_missing", "ref_id": "q1"}]}


def test_a_fact_without_a_source_is_shown(person, test_db):
    ready = _ready(test_db, facts=[_fact("f7", None, None)])

    details = _refused_approval(test_db, person, ready, 422, "apply.fact_without_source")

    assert details == {"facts": [{"fact_id": "f7", "text": "Test fact"}]}


def test_an_approval_needs_the_current_employer(person, test_db):
    ready = _ready(test_db, employer=False)

    _refused_approval(test_db, person, ready, 422, "apply.current_employer_missing")


# ── withdrawApplication (AC-38) ──────────────────────────────────────────────

@pytest.mark.parametrize("status", ["preparing", "paused", "needs_input", "ready", "handoff"])
def test_a_withdrawn_application(person, test_db, status):
    ready = _ready(test_db, status=status)

    body = ok(_withdraw(person, ready.id))

    assert set(body) == SUMMARY_FIELDS
    assert (body["id"], body["status"], body["reason_code"]) == (str(ready.id), "withdrawn", None)
    assert _status(test_db, ready.id) == "withdrawn"


@pytest.mark.parametrize("state", ["queued", "running"])
def test_a_withdrawal_removes_the_submission(person, test_db, state):
    ready = _ready(test_db, status="approved")
    fx.make_submission(test_db, ready.package, ready.snapshot, status=state)

    assert ok(_withdraw(person, ready.id))["status"] == "withdrawn"

    (row,) = _rows(test_db, Submission)
    assert (row.status, row.reason_code) == ("cancelled", "removed_from_queue")


def test_a_withdrawal_after_the_click_is_refused(person, test_db):
    ready = _ready(test_db, status="approved")
    fx.make_submission(test_db, ready.package, ready.snapshot, status="clicking")

    error(_withdraw(person, ready.id), 409, "apply.invalid_state")

    assert _rows(test_db, Submission)[0].status == "clicking"
    assert _status(test_db, ready.id) == "approved"


@pytest.mark.parametrize("status", ["submitted", "unconfirmed", "closed", "withdrawn"])
def test_this_state_cannot_be_withdrawn(person, test_db, status):
    ready = _ready(test_db, status=status)

    error(_withdraw(person, ready.id), 409, "apply.invalid_state", {"status": status})
    assert _status(test_db, ready.id) == status


# ── markSubmittedManually (AC-26) ────────────────────────────────────────────

def test_a_handoff_is_marked_as_sent_at_the_given_time(person, test_db):
    ready = _ready(test_db, status="handoff")
    sent_at = (datetime.now(timezone.utc) - timedelta(days=1)).replace(microsecond=0)

    body = ok(_manual(person, ready.id, submitted_at=sent_at.isoformat()))

    assert set(body) == SUMMARY_FIELDS
    assert (body["status"], body["submitted_via"]) == ("submitted", "manual")
    assert datetime.fromisoformat(body["submitted_at"]) == sent_at
    (row,) = _rows(test_db, Application)
    assert (row.job_id, row.status) == (ready.job.id, "applied")
    assert not _rows(test_db, Submission)   # no part of the Trial Run
    assert [s.sha256 for s in _rows(test_db, PackageSnapshot)] == [ready.sha]


def test_a_manual_sending_without_a_time_has_the_time_of_the_request(person, test_db):
    ready = _ready(test_db, status="handoff")
    start = datetime.now(timezone.utc) - timedelta(seconds=1)

    body = ok(_manual(person, ready.id))

    assert start <= datetime.fromisoformat(body["submitted_at"]) <= datetime.now(timezone.utc)


def test_a_manual_sending_counts_for_the_same_role(person, test_db):
    sent = _ready(test_db, status="handoff")
    ok(_manual(person, sent.id))
    ready = _ready(test_db, employer=False,
                   job=fx.make_job(test_db, title="Backend Developer (m/w/d)"),
                   title="Backend Developer (m/w/d)")

    details = _refused_approval(test_db, person, ready, 409, "apply.role_similar")

    assert [p["package_id"] for p in details["previous"]] == [str(sent.id)]


@pytest.mark.parametrize("body", [
    {"submitted_at": "2999-01-01T00:00:00Z"}, {"submitted_at": "yesterday"}, {"via": "post"},
    {"submitted_at": "0001-01-01T00:00:00+14:00"}],
    ids=["future", "no-date", "extra", "before-year-1"])
def test_a_wrong_manual_sending_is_invalid(person, test_db, body):
    ready = _ready(test_db, status="handoff")

    error(_manual(person, ready.id, **body), 422, "apply.invalid_value")

    assert _status(test_db, ready.id) == "handoff" and not _rows(test_db, Application)


@pytest.mark.parametrize("status", ["preparing", "needs_input", "ready", "approved",
                                    "submitted", "unconfirmed", "closed", "withdrawn"])
def test_only_a_handoff_is_marked_as_sent(person, test_db, status):
    ready = _ready(test_db, status=status)

    error(_manual(person, ready.id), 409, "apply.invalid_state", {"status": status})
    assert _status(test_db, ready.id) == status and not _rows(test_db, Application)


# ── deleteApplicationCopies (AC-31) ──────────────────────────────────────────

def test_the_copies_and_documents_are_deleted(person, setup, started):
    package_id = asyncio.run(setup.ready())
    submission = asyncio.run(setup.approve(package_id, setup.copies(package_id)[-1].sha256))
    for state in ("running", "clicking", "confirmed"):
        repo.advance_submission(setup.db, submission.id, state)
    package = setup.package(package_id)
    cv_id, letter_id, sent_at = package.resume_id, package.cover_letter_id, package.submitted_at
    master = setup.master.id

    body = ok(_purge(person, package_id))

    assert set(body) == SUMMARY_FIELDS
    assert (body["status"], body["submitted_via"]) == ("submitted", "approval")
    assert (body["company"], body["title"]) == ("Example GmbH", "Backend Developer")
    assert body["copies_purged_at"] and body["submitted_at"]
    assert setup.copies(package_id) == [] and sent_at
    package = setup.package(package_id)
    assert (package.answers, package.consents, package.facts) == ([], [], [])
    assert setup.db.get(Resume, cv_id) is None and setup.db.get(CoverLetter, letter_id) is None
    assert setup.db.get(Resume, master) is not None
    assert ok(_purge(person, package_id)) == body


@pytest.mark.parametrize("state", ["queued", "running", "clicking"])
def test_an_active_submission_keeps_the_copies(person, test_db, state):
    ready = _ready(test_db, status="approved")
    fx.make_submission(test_db, ready.package, ready.snapshot, status=state)

    error(_purge(person, ready.id), 409, "apply.submission_active")

    assert len(_rows(test_db, PackageSnapshot)) == 1
    assert test_db.get(ApplicationPackage, ready.id).copies_purged_at is None


# ── getSnapshotDocument (AC-20) ──────────────────────────────────────────────

@pytest.mark.parametrize("document, column", [("cv", "cv_pdf"),
                                              ("cover-letter", "cover_letter_pdf")])
def test_the_pdf_is_the_stored_bytes_of_the_copy(person, setup, started, monkeypatch,
                                                 document, column):
    package_id = asyncio.run(setup.ready())
    copy = setup.copies(package_id)[-1]
    snapshot_id, stored = copy.id, getattr(copy, column)
    setup.master.json_data = {**setup.master.json_data, "summary": "A later change."}
    setup.db.commit()

    async def no_render(*args, **kwargs):
        raise AssertionError("The route must not render")

    monkeypatch.setattr(snapshots, "_render_offline", no_render)

    r = _pdf(person, snapshot_id, document)

    assert r.status_code == 200, r.text[:300]
    assert r.content == stored
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["cache-control"] == "no-store"
    disposition = r.headers["content-disposition"]
    assert ".pdf" in disposition
    for private in ("Example", "Backend", "Erika", "Muster"):
        assert private not in disposition


def test_a_copy_without_a_letter_has_no_letter_pdf(person, test_db):
    ready = _ready(test_db, snapshot={"cover_letter_pdf": None})

    error(_pdf(person, ready.snapshot.id, "cover-letter"), 404, "apply.document_not_found")
    assert _pdf(person, ready.snapshot.id).content == fx.PDF


def test_an_unknown_document_is_not_found(person, test_db):
    ready = _ready(test_db)

    error(_pdf(person, ready.snapshot.id, "photo"), 404, "apply.document_not_found")


def test_deleted_copies_have_no_pdf(person, test_db):
    ready = _ready(test_db)
    snapshot_id = ready.snapshot.id
    ok(_purge(person, ready.id))

    error(_pdf(person, snapshot_id), 404, "apply.document_not_found")


def test_a_copy_that_does_not_agree_with_its_hash_is_not_given(person, test_db):
    ready = _ready(test_db)
    ready.snapshot.cv_pdf = b"%PDF-1.4 other bytes"
    test_db.commit()

    r = _pdf(person, ready.snapshot.id)

    error(r, 404, "apply.document_not_found")
    assert b"other bytes" not in r.content
