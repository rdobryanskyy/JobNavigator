"""T27: the routes of the Application list, request, detail and new preparation.

AC-01, AC-11, AC-14, AC-22, AC-27, AC-37. The fields and codes are those of openapi.yaml
(listApplications, createApplication, getApplication, prepareApplicationAgain).
The draft edit is in test_apply_routes_applications_draft.py.
"""
import asyncio
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import event

from backend.accounts import context as mt
from backend.analyzer import llm_client as L
from backend.apply import approval, sources
from backend.apply.domain.companies import company_key
from backend.models.db import Account, Application, ApplicationPackage, Job
from backend.tests import apply_fixtures as fx
from backend.tests.apply_preparation_harness import (
    CAREER_URL, GH_URL, NEW_GH_URL, VISA, WHY, consent, structure,
)
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    APPS, NOBODY, PIN, SUMMARY_FIELDS, browser, client, error, key, ok, owner, person, program,
    setup, started,
)
from backend.tests.test_apply_documents import CONTROL, _master
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)
from backend.tests.test_apply_unlock import _refused, _unlock
from backend.tests.test_mt_auth import _set_pin

DETAIL_FIELDS = SUMMARY_FIELDS | {
    "company_id", "resume_id", "cover_letter_id", "application_id", "reason_detail", "form_url",
    "form_source", "form_read_status", "questions", "consents", "facts", "open_items",
    "current_snapshot", "submissions"}
QUESTION_FIELDS = {"question_id", "text", "required", "options", "kind", "country", "value",
                   "source", "verified_answer_id"}
SUBMISSION_FIELDS = {"id", "package_id", "company", "title", "mode", "status", "attempt",
                     "reason_code", "approved_at", "approval_expires_at", "created_at",
                     "started_at", "clicked_at", "finished_at", "resolved_at", "marked_error_at"}
BOARD_URL = "https://www.linkedin.com/jobs/view/1"
NOW = datetime(2026, 12, 20, 8, tzinfo=timezone.utc)


def _create(c, job, headers=None, **body):
    return c.post(APPS, json={"job_id": str(job.id), **body}, headers=headers or key())


def _prepare(c, package_id, headers=None, **body):
    return c.post(f"{APPS}/{package_id}/prepare", json=body, headers=headers or key())


def _count(db):
    db.expire_all()
    return db.query(ApplicationPackage).count()


def _package(db, **kw):
    """A row without a vacancy."""
    return fx.make_package(db, None, **kw)


# ── No session, no PIN ───────────────────────────────────────────────────────

@pytest.mark.parametrize("method,path,body", [
    ("GET", APPS, None), ("POST", APPS, {"job_id": NOBODY}), ("GET", f"{APPS}/{NOBODY}", None),
    ("PATCH", f"{APPS}/{NOBODY}", {"consents": []}), ("POST", f"{APPS}/{NOBODY}/prepare", {})])
def test_a_request_without_a_session_is_401(client, method, path, body):
    client.headers.pop("X-API-Key", None)
    client.cookies.clear()
    assert client.request(method, path, json=body, headers=key()).status_code == 401


def test_the_detail_needs_the_pin_and_a_person(browser, test_db, owner):
    package = _package(test_db, reason_detail="SECRET-DETAIL")
    path = f"{APPS}/{package.id}"
    _refused(browser.get(path), "apply.pin_not_set")
    _set_pin(test_db, owner, PIN)
    _refused(browser.get(path), "apply.pin_required")
    browser.cookies.set("jn_account", _unlock(browser, PIN).cookies["jn_account"])
    r = browser.get(path, headers=program(owner.id))
    _refused(r, "apply.human_only")
    assert "SECRET-DETAIL" not in r.text and "Example GmbH" not in r.text


# ── Another account (AC-22) ──────────────────────────────────────────────────

def test_a_row_of_another_account_does_not_exist(person, setup, started, stranger):
    with stranger() as other:
        job = fx.make_job(other, url=GH_URL, source="direct")
        package = fx.make_package(other, job)
        job_id, package_id = str(job.id), str(package.id)

    missing = "apply.application_not_found"
    for value in (package_id, NOBODY, "not-an-id"):
        error(person.get(f"{APPS}/{value}"), 404, missing)
        error(person.patch(f"{APPS}/{value}", json={"consents": []}), 404, missing)
        error(_prepare(person, value), 404, missing)
    for value in (job_id, NOBODY):
        error(person.post(APPS, json={"job_id": value}, headers=key()), 404, "job.not_found")
    assert ok(person.get(APPS))["items"] == [] and started == []
    with stranger() as other:
        assert other.get(ApplicationPackage, uuid.UUID(package_id)).status == "ready"


# ── createApplication ────────────────────────────────────────────────────────

def test_a_new_request_starts_the_preparation(person, setup, started):
    job = setup.job()

    body = ok(_create(person, job), 202)

    assert set(body) == SUMMARY_FIELDS
    assert (body["job_id"], body["company"], body["title"]) == (
        str(job.id), "Example GmbH", "Backend Developer")
    assert (body["origin"], body["status"], body["reason_code"], body["ats"]) == (
        "manual", "preparing", None, "greenhouse")
    assert setup.package(uuid.UUID(body["id"])).form_read_status == "requested"
    assert setup.model.calls == [] and _count(setup.db) == 1


def test_a_second_request_gives_the_existing_package(person, setup, started):
    job = setup.job()
    first = ok(_create(person, job), 202)
    package = setup.package(uuid.UUID(first["id"]))
    requested_at, starts = package.form_requested_at, list(started)

    second = ok(_create(person, job), 200)

    assert set(second) == SUMMARY_FIELDS and second["id"] == first["id"]
    assert _count(setup.db) == 1 and started == starts
    assert setup.package(package.id).form_requested_at == requested_at


def test_a_sent_package_of_the_same_vacancy_is_still_given_back(person, setup, started):
    job = setup.job()
    package = fx.make_package(setup.db, job, status="submitted")
    setup.db.add(Application(job_id=job.id, status="applied"))
    setup.db.commit()

    assert ok(_create(person, job), 200)["id"] == str(package.id)


def test_a_pasted_link_of_a_board_vacancy_is_used(person, setup, started):
    job = setup.board_job(company="Board Name")

    body = ok(_create(person, job, form_url=NEW_GH_URL, company="Example GmbH"), 202)

    package = setup.package(uuid.UUID(body["id"]))
    assert (package.form_url, package.form_source, package.company) == (
        NEW_GH_URL, "pasted", "Example GmbH")


@pytest.mark.parametrize("url", [BOARD_URL, "https://no-such-host.invalid/apply",
                                 "ftp://careers.example.test/x"])
def test_a_link_that_is_no_employer_form_is_refused(person, setup, started, url):
    r = _create(person, setup.board_job(), form_url=url, company="Example GmbH")

    error(r, 422, "apply.form_url_not_allowed")
    assert _count(setup.db) == 0 and started == []


@pytest.mark.parametrize("body, field", [
    ({"form_url": CAREER_URL}, "company"),
    ({"form_url": CAREER_URL, "company": ""}, "company"),
    ({"form_url": CAREER_URL, "company": "   "}, "company"),
    ({"job_id": "not-an-id"}, "job_id"),
    ({"job_id": None}, "job_id"),
    ({"mode": "unattended"}, "mode")])
def test_a_wrong_create_body_is_invalid(person, setup, started, body, field):
    job = setup.board_job()

    r = person.post(APPS, json={"job_id": str(job.id), **body}, headers=key())

    assert error(r, 422, "apply.invalid_value")["details"]["field"] == field
    assert _count(setup.db) == 0 and started == []


def test_without_a_confirmed_master_cv_there_is_no_package(person, setup, started):
    setup.master.master_confirmed_hash = None
    setup.db.commit()

    error(_create(person, setup.job()), 409, "apply.master_cv_not_confirmed")

    assert _count(setup.db) == 0 and started == []


@pytest.mark.parametrize("case", ["tracker", "tracker_of_the_merged", "package_of_the_merged"])
def test_an_application_for_the_vacancy_blocks_a_second_one(person, setup, started, case):
    first = setup.job(url=NEW_GH_URL)
    job = setup.job() if case == "tracker" else setup.job(duplicate_of=first.id)
    target = job if case == "tracker" else first
    if case.startswith("tracker"):
        setup.db.add(Application(job_id=target.id, status="applied"))
        setup.db.commit()
    else:
        fx.make_package(setup.db, target, status="submitted")
    before = _count(setup.db)

    error(_create(person, job), 409, "apply.already_applied")

    assert _count(setup.db) == before and started == []


# ── Idempotency-Key ──────────────────────────────────────────────────────────

def _key_field(r):
    body = error(r, 422, "apply.invalid_value")
    assert body["details"]["field"].lower().replace("_", "-") == "idempotency-key", body


@pytest.mark.parametrize("operation, status", [("create", 202), ("prepare", 202)])
def test_a_parallel_retry_gets_the_first_reply(person, setup, started, monkeypatch, operation,
                                               status):
    """The client repeats the request while the first one still asks the site of the form."""
    if operation == "create":
        path, body = APPS, {"job_id": str(setup.job().id)}
    else:
        package = fx.make_package(setup.db, setup.board_job(), status="handoff")
        path = f"{APPS}/{package.id}/prepare"
        body = {"form_url": NEW_GH_URL, "company": "Sample AG"}
    employer_form = sources.employer_form

    async def slow(*args, **kwargs):
        await asyncio.sleep(0.2)
        return await employer_form(*args, **kwargs)

    monkeypatch.setattr(sources, "employer_form", slow)
    headers, cookies = key(), {c.name: c.value for c in person.cookies.jar}

    async def both():
        async def send(delay):
            await asyncio.sleep(delay)
            transport = httpx.ASGITransport(app=person.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver",
                                         cookies=cookies) as c:
                return await c.post(path, json=body, headers=headers)
        return await asyncio.gather(send(0), send(0.05))

    first, second = asyncio.run(both())

    assert ok(first, status) == ok(second, status)
    assert len(started) == 1
    assert ok(person.post(path, json=body, headers=headers), status) == first.json()


@pytest.mark.parametrize("headers", [{}, {"Idempotency-Key": "abc"}])
def test_a_request_without_a_usable_key_is_refused(person, setup, started, headers):
    job = setup.job()
    package = fx.make_package(setup.db, setup.job(url=NEW_GH_URL), status="handoff")

    _key_field(person.post(APPS, json={"job_id": str(job.id)}, headers=headers))
    _key_field(person.post(f"{APPS}/{package.id}/prepare", json={}, headers=headers))

    assert _count(setup.db) == 1 and started == []


def test_a_repeated_create_gives_the_first_reply(person, setup, started):
    job, headers = setup.job(), key()
    first = ok(_create(person, job, headers), 202)
    package = setup.package(uuid.UUID(first["id"]))
    package.status = "ready"
    setup.db.commit()
    starts = list(started)

    assert ok(_create(person, job, headers), 202) == first
    assert started == starts and _count(setup.db) == 1


def test_a_key_with_another_body_is_refused(person, setup, started):
    headers = key()
    ok(_create(person, setup.job(), headers), 202)

    _key_field(_create(person, setup.job(url=NEW_GH_URL), headers))

    assert _count(setup.db) == 1


def test_the_key_belongs_to_one_account(person, setup, started, stranger, test_db):
    headers = key()
    mine = ok(_create(person, setup.job(), headers), 202)
    other_id = test_db.query(Account.id).filter(Account.role == "owner").scalar()
    with stranger() as other:
        member_id = mt.current_account.get()
        _master(other)
        job = fx.make_job(other, url=GH_URL, source="direct")
        job_id = str(job.id)
    assert member_id != other_id

    person.cookies.delete("jn_account")
    body = ok(person.post(APPS, json={"job_id": job_id},
                          headers={**headers, **program(member_id)}), 202)

    assert body["id"] != mine["id"] and body["job_id"] == job_id


def test_a_repeated_prepare_starts_no_new_work(person, setup, started):
    package = fx.make_package(setup.db, setup.job(), status="withdrawn", form_url=GH_URL,
                              form_source="career_page")
    headers = key()
    first = ok(_prepare(person, package.id, headers), 202)
    requested_at, starts = setup.package(package.id).form_requested_at, list(started)

    assert ok(_prepare(person, package.id, headers), 202) == first

    assert setup.package(package.id).form_requested_at == requested_at and started == starts


def test_a_prepare_key_of_another_application_is_not_replayed(person, setup, started):
    first = fx.make_package(setup.db, setup.job(), status="withdrawn")
    second = fx.make_package(setup.db, setup.job(url=NEW_GH_URL), status="withdrawn")
    headers = key()
    ok(_prepare(person, first.id, headers), 202)

    _key_field(_prepare(person, second.id, headers))

    assert setup.package(second.id).status == "withdrawn"


# ── prepareApplicationAgain (AC-37) ──────────────────────────────────────────

@pytest.mark.parametrize("status", ["needs_input", "ready", "handoff", "withdrawn"])
def test_prepare_starts_again_and_the_old_copy_is_not_approvable(person, setup, started, status):
    package_id = asyncio.run(setup.ready())
    old = setup.copies(package_id)[-1].sha256
    setup.package(package_id).status = status
    setup.db.commit()

    body = ok(_prepare(person, package_id), 202)

    assert set(body) == SUMMARY_FIELDS
    assert (body["id"], body["status"], body["reason_code"]) == (str(package_id), "preparing", None)
    assert setup.package(package_id).form_read_status == "requested"
    with pytest.raises(approval.ApprovalError):
        asyncio.run(setup.approve(package_id, old))


def test_prepare_takes_a_pasted_link_after_a_handoff(person, setup, started):
    package = fx.make_package(setup.db, setup.board_job(), status="handoff",
                              reason_code="channel_unsupported")

    body = ok(_prepare(person, package.id, form_url=NEW_GH_URL, company="Sample AG"), 202)

    assert (body["company"], body["status"], body["ats"]) == ("Sample AG", "preparing",
                                                             "greenhouse")
    row = setup.package(package.id)
    assert (row.form_url, row.form_source) == (NEW_GH_URL, "pasted")


@pytest.mark.parametrize("status", [
    "preparing", "paused", "approved", "submitted", "unconfirmed", "closed"])
def test_prepare_is_refused_in_this_state(person, setup, started, status):
    package = fx.make_package(setup.db, setup.job(), status=status)

    error(_prepare(person, package.id), 409, "apply.invalid_state", {"status": status})

    assert setup.package(package.id).status == status and started == []


def test_prepare_needs_a_confirmed_master_cv(person, setup, started):
    package = fx.make_package(setup.db, setup.job(), status="handoff")
    setup.master.master_confirmed_hash = None
    setup.db.commit()

    error(_prepare(person, package.id), 409, "apply.master_cv_not_confirmed")

    assert setup.package(package.id).status == "handoff"


@pytest.mark.parametrize("body, code, field", [
    ({"form_url": BOARD_URL, "company": "Example GmbH"}, "apply.form_url_not_allowed", None),
    ({"form_url": CAREER_URL}, "apply.invalid_value", "company"),
    ({"status": "ready"}, "apply.invalid_value", "status")])
def test_a_wrong_prepare_body_changes_nothing(person, setup, started, body, code, field):
    package = fx.make_package(setup.db, setup.board_job(), status="handoff")

    reply = error(_prepare(person, package.id, **body), 422, code)

    assert field is None or reply["details"]["field"] == field
    assert setup.package(package.id).status == "handoff" and started == []


# ── getApplication (AC-01, AC-14) ────────────────────────────────────────────

def test_the_detail_shows_answers_sources_consents_and_the_copy(person, setup, started):
    pool = consent("c_pool", "Keep my data in your talent pool.", False)
    must = consent("c_processing", "I consent to the processing of my personal data for this application.",
                   True)
    job = setup.job()
    package_id = asyncio.run(setup.ready(job, form=structure(consents=[must, pool])))
    copy = setup.copies(package_id)[-1]

    body = ok(person.get(f"{APPS}/{package_id}"))

    assert set(body) == DETAIL_FIELDS
    assert (body["id"], body["job_id"], body["status"]) == (str(package_id), str(job.id), "ready")
    package = setup.package(package_id)
    assert body["resume_id"] == str(package.resume_id)
    assert body["cover_letter_id"] == str(package.cover_letter_id)
    assert (body["form_url"], body["form_source"], body["form_read_status"]) == (
        GH_URL, "career_page", "done")
    assert all(set(q) == QUESTION_FIELDS for q in body["questions"])
    asked = {q["question_id"]: q for q in body["questions"]}
    assert (asked["question_1001"]["text"], asked["question_1001"]["source"],
            asked["question_1001"]["verified_answer_id"]) == (
        VISA, "verified_answer", str(setup.visa))
    assert (asked["question_1003"]["text"], asked["question_1003"]["value"],
            asked["question_1003"]["source"]) == (WHY, CONTROL, "model_draft")
    assert body["consents"] == [{**must, "accepted": True}, {**pool, "accepted": False}]
    assert body["facts"] and all(
        set(f) == {"fact_id", "text", "document", "source", "source_ref"} for f in body["facts"])
    assert body["open_items"] == [] and body["submissions"] == []
    shown = body["current_snapshot"]
    assert set(shown) == {"id", "version", "sha256", "has_cover_letter", "created_at"}
    assert (shown["id"], shown["version"], shown["sha256"], shown["has_cover_letter"]) == (
        str(copy.id), copy.version, copy.sha256, True)


def test_the_detail_of_a_handoff_gives_the_reason_and_no_copy(person, test_db):
    package = _package(test_db, status="handoff", reason_code="captcha_required",
                       reason_detail="The form has a CAPTCHA.", company=None, company_key=None)

    body = ok(person.get(f"{APPS}/{package.id}"))

    assert set(body) == DETAIL_FIELDS
    assert (body["company"], body["reason_code"], body["reason_detail"]) == (
        None, "captcha_required", "The form has a CAPTCHA.")
    assert body["current_snapshot"] is None and body["form_url"] is None


def test_the_detail_lists_the_submissions_newest_first(person, test_db):
    job = fx.make_job(test_db)
    package = fx.make_package(test_db, job, status="approved")
    copy = fx.make_snapshot(test_db, package)
    old = fx.make_submission(test_db, package, copy, status="cancelled",
                             reason_code="removed_from_queue", created_at=NOW)
    new = fx.make_submission(test_db, package, copy, approved_at=NOW,
                             created_at=NOW + timedelta(hours=1))

    shown = ok(person.get(f"{APPS}/{package.id}"))["submissions"]

    assert [s["id"] for s in shown] == [str(new.id), str(old.id)]
    assert all(set(s) == SUBMISSION_FIELDS for s in shown)
    approved, expires = (datetime.fromisoformat(shown[0][name].replace("Z", "+00:00"))
                         for name in ("approved_at", "approval_expires_at"))
    assert expires - approved == timedelta(hours=72)
    assert (shown[0]["package_id"], shown[0]["company"]) == (str(package.id), "Example GmbH")


# ── listApplications ─────────────────────────────────────────────────────────

def _three(db):
    return [str(_package(db, status=status, updated_at=NOW + timedelta(hours=hour),
                         reason_code=code, reason_detail="SECRET-DETAIL",
                         answers=[{"value": "SECRET-ANSWER"}]).id)
            for hour, status, code in ((1, "ready", "score_below_minimum"),
                                       (2, "handoff", "captcha_required"), (3, "preparing", None))]


def test_the_list_has_the_summaries_newest_first_without_content(browser, test_db, owner):
    ids = _three(test_db)

    r = browser.get(APPS)
    body = ok(r)

    assert set(body) == {"items", "has_next", "has_prev", "next_cursor"}
    assert [i["id"] for i in body["items"]] == ids[::-1]
    assert all(set(i) == SUMMARY_FIELDS for i in body["items"])
    assert [i["reason_code"] for i in body["items"]] == [None, "captcha_required",
                                                         "score_below_minimum"]
    assert (body["has_next"], body["has_prev"], body["next_cursor"]) == (False, False, None)
    assert "SECRET" not in r.text


def test_the_list_filters_by_states_and_pages_by_cursor(person, test_db):
    ready, handoff, preparing = _three(test_db)
    ids = lambda query: [i["id"] for i in ok(person.get(APPS + query))["items"]]

    assert ids("?status=ready,handoff") == [handoff, ready]
    assert ids("?status=preparing") == [preparing]
    first = ok(person.get(APPS + "?limit=2"))
    assert (first["has_next"], first["has_prev"]) == (True, False)
    second = ok(person.get(APPS, params={"limit": 2, "after": first["next_cursor"]}))
    assert [i["id"] for i in second["items"]] == [ready]
    assert (second["has_next"], second["has_prev"], second["next_cursor"]) == (False, True, None)


@pytest.mark.parametrize("query, field", [
    ("limit=0", "limit"), ("limit=101", "limit"), ("status=nothing", "status"),
    ("status=ready,nothing", "status"), ("after=%21%21", "after"), ("before=abc", "before"),
    (f"after={'a' * 201}", "after"), ("after=YQ==&before=YQ==", "before")])
def test_a_wrong_list_value_is_invalid(person, query, field):
    error(person.get(f"{APPS}?{query}"), 422, "apply.invalid_value", {"field": field})


@pytest.mark.parametrize("code", ["blocklist_match", "company_similar"])
def test_a_reason_that_shows_the_blocklist_is_hidden_without_the_pin(browser, test_db, owner, code):
    job = fx.make_job(test_db)
    fx.make_package(test_db, job, reason_code=code)
    shown = lambda **kw: ok(browser.get(APPS, **kw))["items"][0]["reason_code"]

    assert shown() == "hidden"
    _set_pin(test_db, owner, PIN)
    assert shown() == "hidden"
    browser.cookies.set("jn_account", _unlock(browser, PIN).cookies["jn_account"])
    assert shown() == code
    assert shown(headers=program(owner.id)) == "hidden"


def test_the_existing_package_of_a_create_hides_the_blocklist_reason(browser, test_db, owner):
    job = fx.make_job(test_db)
    fx.make_package(test_db, job, reason_code="blocklist_match")

    assert ok(_create(browser, job), 200)["reason_code"] == "hidden"


def test_a_list_of_500_reads_no_pdf_and_no_row_by_row(person, test_db):
    test_db.add_all([ApplicationPackage(
        company="Example GmbH", company_key=company_key("Example GmbH"), title=f"Role {n}",
        origin="manual", status="ready", updated_at=NOW + timedelta(seconds=n))
        for n in range(500)])
    test_db.commit()
    newest = test_db.query(ApplicationPackage).order_by(
        ApplicationPackage.updated_at.desc()).first()
    fx.make_snapshot(test_db, newest)
    statements = []

    def record(_conn, _cursor, statement, *_args):
        statements.append(statement.lower())

    engine = test_db.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        ok(person.get(APPS + "?limit=1"))
        one = len(statements)
        statements.clear()
        body = ok(person.get(APPS + "?limit=100"))
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(body["items"]) == 100 and body["has_next"]
    assert len(statements) <= one
    assert not [s for s in statements if "package_snapshots" in s or "_pdf" in s]


# ── The background (AC-11, AC-27) ────────────────────────────────────────────

def _reply_before_the_model(person, setup, monkeypatch, job):
    """POST the request to the app while the model waits. Returns (status, body, early)."""
    from backend.main import app

    release, model = threading.Event(), L._call_ollama
    expired = []

    async def slow(*args, **kwargs):
        for _ in range(500):
            if release.is_set():
                return await model(*args, **kwargs)
            await asyncio.sleep(0.01)
        expired.append(True)
        return await model(*args, **kwargs)

    monkeypatch.setattr(L, "_call_ollama", slow)
    payload = json.dumps({"job_id": str(job.id)}).encode()
    cookie = "; ".join(f"{c.name}={c.value}" for c in person.cookies.jar)
    headers = {"host": "testserver", "content-type": "application/json", "cookie": cookie,
               "content-length": str(len(payload)), **key()}
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
             "scheme": "http", "path": APPS, "raw_path": APPS.encode(), "query_string": b"",
             "root_path": "", "client": ("testclient", 1), "server": ("testserver", 80),
             "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]}

    async def run():
        replied, messages, sent = asyncio.Event(), [], [False]

        async def receive():
            if sent[0]:
                await asyncio.Event().wait()
            sent[0] = True
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message):
            messages.append(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                replied.set()

        call = asyncio.create_task(app(scope, receive, send))
        await asyncio.wait_for(replied.wait(), 20)
        early = not expired
        status = messages[0]["status"]
        body = json.loads(b"".join(m.get("body", b"") for m in messages[1:]))
        release.set()
        await asyncio.wait_for(call, 20)
        for _ in range(500):   # the background run ends
            setup.db.expire_all()
            row = setup.db.query(ApplicationPackage).first()
            if row and row.status != "preparing":
                break
            await asyncio.sleep(0.01)
        return status, body, early

    return asyncio.run(run())


@pytest.mark.parametrize("down, end", [
    (False, ("handoff", "channel_unsupported")), (True, ("paused", "ai_unavailable"))])
def test_the_reply_does_not_wait_for_the_local_ai(person, setup, monkeypatch, down, end):
    if down:
        setup.model.error = L.LocalAIUnavailable("the server is down")
    job = setup.board_job()

    status, body, early = _reply_before_the_model(person, setup, monkeypatch, job)

    assert status == 202, body
    assert early, "the reply waited for the model"
    assert body["status"] == "preparing"
    package = setup.package(uuid.UUID(body["id"]))
    assert (package.status, package.reason_code) == end
    assert setup.model.cloud == []
    if not down:   # AC-11: the documents are ready for the Handoff
        assert package.resume_id and package.cover_letter_id
