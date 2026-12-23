"""T29: the routes of the Submissions (queue, record, cancel, result, error mark).

AC-12, AC-15, AC-16, AC-20, AC-21, AC-22, AC-33, AC-38. The fields and codes are those of
openapi.yaml (tag submissions). The stop, resume and Unattended Mode routes are in
test_apply_routes_sending_control.py and test_apply_routes_unattended.py.
"""
import logging
from datetime import timedelta

import pytest

from backend.models.db import Application, ApplicationPackage, PackageSnapshot, Submission, utcnow
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    NOBODY, PIN, browser, client, error, ok, owner, person, program,
)
from backend.tests.apply_routes_sending_harness import (
    ANSWER, COMPANY, CONSENT, FACT, MISSING, QUESTION, SENDING, SUBS, SUMMARY, TITLE, UNATTENDED,
    everything, make, missing, mode_on, moment, row_of, settings, states, summary,
)
from backend.tests.r4_support import API_KEY
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)
from backend.tests.test_apply_unlock import _refused, _unlock
from backend.tests.test_mt_auth import _set_pin

ALL_STATUSES = ["queued", "running", "clicking", "confirmed", "unconfirmed", "failed", "handoff",
                "cancelled"]
RESULTS = ("confirmed", "unconfirmed", "failed")
OPERATIONS = [
    ("GET", SUBS, None), ("GET", f"{SUBS}/{NOBODY}", None),
    ("POST", f"{SUBS}/{NOBODY}/cancel", None),
    ("POST", f"{SUBS}/{NOBODY}/result", {"received": True}),
    ("POST", f"{SUBS}/{NOBODY}/error-mark", None),
    ("GET", SENDING, None), ("POST", f"{SENDING}/stop", None),
    ("POST", f"{SENDING}/resume", None), ("GET", UNATTENDED, None),
    ("PUT", UNATTENDED, {"allowed_ats": ["greenhouse"], "min_score": 80, "daily_limit": 5}),
    ("PATCH", UNATTENDED, {"min_score": 85}), ("DELETE", UNATTENDED, None)]
HUMAN_ONLY = [
    ("GET", "{id}", None), ("POST", "{id}/cancel", None),
    ("POST", "{id}/result", {"received": True}), ("POST", "{id}/error-mark", None),
    ("POST", f"{SENDING}/resume", None),
    ("PUT", UNATTENDED, {"allowed_ats": ["greenhouse"], "min_score": 90, "daily_limit": 9}),
    ("PATCH", UNATTENDED, {"min_score": 90}), ("DELETE", UNATTENDED, None)]


# ── 401 and 403 (AC-33, AC-28) ───────────────────────────────────────────────

@pytest.mark.parametrize("method,path,body", OPERATIONS)
def test_a_request_without_a_session_is_401(client, test_db, method, path, body):
    client.headers.pop("X-API-Key", None)
    client.cookies.clear()
    assert client.request(method, path, json=body).status_code == 401
    assert settings(test_db) is None

    r = client.request(method, path, json=body, headers={"X-API-Key": API_KEY})
    assert r.status_code != 405 and r.json() != {"detail": "Not Found"}, "the route is missing"


@pytest.mark.parametrize("method,path,body", HUMAN_ONLY)
def test_a_change_needs_the_pin_and_a_person(browser, test_db, owner, method, path, body):
    status = {"{id}/cancel": "queued", "{id}/error-mark": "confirmed"}.get(path, "unconfirmed")
    sent = make(test_db, status)
    mode_on(test_db, sending_stopped_at=utcnow())
    if "{id}" in path:
        path = f"{SUBS}/{path.format(id=sent.id)}"
    kw = {"json": body} if body else {}
    before = everything(test_db)

    _refused(browser.request(method, path, **kw), "apply.pin_not_set")
    _set_pin(test_db, owner, PIN)
    _refused(browser.request(method, path, **kw), "apply.pin_required")
    browser.cookies.set("jn_account", _unlock(browser, PIN).cookies["jn_account"])
    r = browser.request(method, path, headers=program(owner.id), **kw)
    _refused(r, "apply.human_only")

    assert COMPANY not in r.text and ANSWER not in r.text
    assert everything(test_db) == before


def test_a_program_can_read_the_queue_and_the_states(client, test_db, owner):
    make(test_db)
    for path in (SUBS, SENDING, UNATTENDED):
        r = client.get(path)
        assert r.status_code == 200, f"{path}: {r.text}"
        assert ANSWER not in r.text


# ── listSubmissions ──────────────────────────────────────────────────────────

def test_the_list_needs_no_pin_and_has_no_content(browser, test_db, owner):
    _set_pin(test_db, owner, PIN)
    sent = make(test_db)

    body = ok(browser.get(SUBS))

    assert set(body) == {"items", "has_next", "has_prev", "next_cursor"}
    assert (body["has_next"], body["has_prev"], body["next_cursor"]) == (False, False, None)
    [item] = body["items"]
    assert set(item) == SUMMARY
    assert (item["id"], item["package_id"], item["company"], item["title"]) == (
        str(sent.id), str(sent.package_id), COMPANY, TITLE)
    assert (item["mode"], item["status"], item["attempt"], item["reason_code"]) == (
        "approval", "queued", 0, None)
    assert moment(item["approval_expires_at"]) - moment(item["approved_at"]) == timedelta(hours=72)


def test_an_unattended_item_has_no_approval(client, test_db):
    make(test_db, mode="unattended")

    [item] = ok(client.get(SUBS))["items"]

    assert (item["approved_at"], item["approval_expires_at"]) == (None, None)


def test_the_list_filters_by_one_or_more_statuses(client, test_db):
    made = {status: str(make(test_db, status).id) for status in ALL_STATUSES}

    def ids(query=""):
        return {item["id"] for item in ok(client.get(f"{SUBS}{query}"))["items"]}

    assert ids() == set(made.values())
    assert ids("?status=queued") == {made["queued"]}
    assert ids("?status=failed,unconfirmed") == {made["failed"], made["unconfirmed"]}


def test_the_cursors_walk_each_submission_one_time(client, test_db):
    made = {str(make(test_db).id) for _ in range(5)}

    pages, cursor = [], ""
    for _ in range(3):
        page = ok(client.get(f"{SUBS}?limit=2{cursor}"))
        pages.append(page)
        cursor = f"&after={page['next_cursor']}"

    ids = [[item["id"] for item in page["items"]] for page in pages]
    assert [len(part) for part in ids] == [2, 2, 1]
    assert {value for part in ids for value in part} == made
    assert [(p["has_next"], p["has_prev"]) for p in pages] == [
        (True, False), (True, True), (False, True)]
    assert pages[2]["next_cursor"] is None
    back = ok(client.get(f"{SUBS}?limit=2&before={pages[0]['next_cursor']}"))
    assert [item["id"] for item in back["items"]] == ids[0][:1]


@pytest.mark.parametrize("query,field", [
    ("status=lost", "status"), ("status=queued,lost", "status"), ("limit=0", "limit"),
    ("limit=101", "limit"), ("after=%21%21", "after"), ("before=%21%21", "before"),
    ("after=a&before=b", "before"), (f"after={'a' * 201}", "after")])
def test_a_wrong_list_value_is_422(client, test_db, query, field):
    error(client.get(f"{SUBS}?{query}"), 422, "apply.invalid_value", {"field": field})


@pytest.mark.parametrize("reason", ["blocklist_match", "company_similar"])
def test_a_reason_of_the_blocklist_is_hidden_without_the_pin(browser, test_db, owner, reason):
    make(test_db, "cancelled", reason_code=reason)
    _set_pin(test_db, owner, PIN)

    assert ok(browser.get(SUBS))["items"][0]["reason_code"] == "hidden"
    browser.cookies.set("jn_account", _unlock(browser, PIN).cookies["jn_account"])
    assert ok(browser.get(SUBS))["items"][0]["reason_code"] == reason


# ── getSubmission (AC-20) ────────────────────────────────────────────────────

def test_the_record_is_the_approved_copy(person, test_db):
    sent = make(test_db, "confirmed", confirmation_text="Test confirmation")
    package = row_of(test_db, ApplicationPackage, sent.package_id)
    package.answers, package.consents, package.facts = [{**QUESTION, "value": "later"}], [], []
    package.form_url = "https://jobs.example.test/changed"
    test_db.commit()
    copy = row_of(test_db, PackageSnapshot, sent.snapshot_id)
    digest, version, copy_id = copy.sha256, copy.version, str(copy.id)

    body = ok(person.get(f"{SUBS}/{sent.id}"))

    assert set(body) == SUMMARY | {"reason_detail", "confirmation_text", "content"}
    assert (body["status"], body["mode"], body["attempt"], body["reason_detail"],
            body["confirmation_text"]) == (
        "confirmed", "approval", 1, None, "Test confirmation")
    assert moment(body["finished_at"]) >= moment(body["started_at"])
    content = body["content"]
    assert set(content) == {"snapshot", "form_url", "questions", "consents", "facts"}
    shot = content["snapshot"]
    assert set(shot) == {"id", "version", "sha256", "has_cover_letter", "created_at"}
    assert (shot["id"], shot["version"], shot["sha256"], shot["has_cover_letter"]) == (
        copy_id, version, digest, True)
    assert content["form_url"] == "https://jobs.example.test/apply"
    assert content["questions"] == [QUESTION]
    assert content["consents"] == [CONSENT] and content["facts"] == [FACT]


def test_the_record_shows_the_copy_of_that_submission_not_the_newest(person, test_db):
    from backend.tests.apply_fixtures import make_snapshot
    sent = make(test_db, "failed")
    package = row_of(test_db, ApplicationPackage, sent.package_id)
    make_snapshot(test_db, package, version=2, answers=[{**QUESTION, "value": "newer"}])

    content = ok(person.get(f"{SUBS}/{sent.id}"))["content"]

    assert content["snapshot"]["version"] == 1 and content["questions"] == [QUESTION]


def test_the_record_after_the_delete_of_the_copies_has_no_content(person, test_db):
    sent = make(test_db, "confirmed", reason_detail="kept detail")
    row = row_of(test_db, Submission, sent.id)
    row.snapshot_id = row.snapshot_sha256 = None
    test_db.commit()

    body = ok(person.get(f"{SUBS}/{sent.id}"))

    assert body["content"] is None and body["reason_detail"] == "kept detail"


# ── Unknown and foreign rows (AC-22) ─────────────────────────────────────────

def _one_row_calls(c, value):
    return (c.get(f"{SUBS}/{value}"), c.post(f"{SUBS}/{value}/cancel"),
            c.post(f"{SUBS}/{value}/result", json={"received": True}),
            c.post(f"{SUBS}/{value}/error-mark"))


@pytest.mark.parametrize("value", [NOBODY, "not-an-id"])
def test_an_unknown_submission_is_404(person, test_db, value):
    for response in _one_row_calls(person, value):
        missing(response)


@pytest.mark.parametrize("status", ["queued", "unconfirmed"])
def test_a_submission_of_another_account_does_not_exist(person, test_db, stranger, status):
    with stranger() as other:
        sent_id = make(other, status).id
        before = everything(other)

    for response in _one_row_calls(person, sent_id):
        missing(response)

    assert ok(person.get(SUBS))["items"] == []
    assert settings(test_db) is None
    with stranger() as other:
        assert everything(other) == before


# ── cancelSubmission (AC-15, AC-38) ──────────────────────────────────────────

def test_cancel_removes_a_queued_submission(person, test_db):
    sent = make(test_db)

    body = summary(person.post(f"{SUBS}/{sent.id}/cancel"))

    assert (body["status"], body["reason_code"]) == ("cancelled", "removed_from_queue")
    assert moment(body["finished_at"])
    assert states(test_db, sent) == ("cancelled", "ready")


@pytest.mark.parametrize("status", [s for s in ALL_STATUSES if s != "queued"])
def test_cancel_of_a_submission_that_is_not_queued_is_409(person, test_db, status):
    sent = make(test_db, status)
    before = everything(test_db)

    error(person.post(f"{SUBS}/{sent.id}/cancel"), 409, "apply.invalid_state",
          {"status": status})

    assert everything(test_db) == before


# ── resolveSubmission (AC-21, AC-12) ─────────────────────────────────────────

def test_a_received_application_is_confirmed_and_counts_for_the_trial_run(person, test_db):
    sent = make(test_db, "unconfirmed")

    body = summary(person.post(f"{SUBS}/{sent.id}/result", json={"received": True}))

    assert body["status"] == "confirmed" and moment(body["resolved_at"])
    assert states(test_db, sent) == ("confirmed", "submitted")
    assert test_db.query(Application).one().status == "applied"
    assert ok(person.get(UNATTENDED))["trial_run"]["confirmed"] == 1


def test_a_missing_application_is_failed_and_ready_again(person, test_db):
    sent = make(test_db, "unconfirmed")

    body = summary(person.post(f"{SUBS}/{sent.id}/result", json={"received": False}))

    assert (body["status"], body["reason_code"]) == ("failed", "not_received")
    assert states(test_db, sent) == ("failed", "ready")
    assert test_db.query(Application).count() == 0


@pytest.mark.parametrize("status", [s for s in ALL_STATUSES if s != "unconfirmed"])
def test_a_result_for_another_state_is_409(person, test_db, status):
    sent = make(test_db, status)
    before = everything(test_db)

    error(person.post(f"{SUBS}/{sent.id}/result", json={"received": False}), 409,
          "apply.invalid_state", {"status": status})

    assert everything(test_db) == before


@pytest.mark.parametrize("body,field", [
    ({}, "received"), ({"received": None}, "received"), ({"received": "perhaps"}, "received"),
    ({"received": True, "extra": 1}, "extra")])
def test_a_wrong_result_body_is_422(person, test_db, body, field):
    sent = make(test_db, "unconfirmed")

    error(person.post(f"{SUBS}/{sent.id}/result", json=body), 422, "apply.invalid_value",
          {"field": field})

    assert states(test_db, sent) == ("unconfirmed", "unconfirmed")


# ── markSubmissionError (AC-12, AC-16) ───────────────────────────────────────

@pytest.mark.parametrize("status", RESULTS)
def test_an_error_mark_turns_the_mode_off_and_starts_the_trial_run_again(person, test_db, status):
    mode_on(test_db)
    sent = make(test_db, status)
    approved, unattended = make(test_db), make(test_db, mode="unattended")

    body = summary(person.post(f"{SUBS}/{sent.id}/error-mark"))

    assert body["status"] == status and moment(body["marked_error_at"])
    state = ok(person.get(UNATTENDED))
    assert (state["enabled_at"], state["off_reason"]) == (None, "marked_error")
    assert state["trial_run"]["confirmed"] == 0 and moment(state["trial_run"]["since"])
    assert states(test_db, unattended) == ("cancelled", "ready")
    assert states(test_db, approved) == ("queued", "approved")


def test_a_second_error_mark_changes_nothing(person, test_db):
    sent = make(test_db, "confirmed")
    first = summary(person.post(f"{SUBS}/{sent.id}/error-mark"))
    before = everything(test_db)

    assert summary(person.post(f"{SUBS}/{sent.id}/error-mark")) == first
    assert everything(test_db) == before


@pytest.mark.parametrize("status", [s for s in ALL_STATUSES if s not in RESULTS])
def test_an_error_mark_without_a_result_is_409(person, test_db, status):
    mode_on(test_db)
    sent = make(test_db, status)
    before = everything(test_db)

    error(person.post(f"{SUBS}/{sent.id}/error-mark"), 409, "apply.invalid_state",
          {"status": status})

    assert everything(test_db) == before


# ── Logs ─────────────────────────────────────────────────────────────────────

def test_no_company_title_or_answer_is_in_the_log(person, test_db, caplog):
    queued, unsure = make(test_db), make(test_db, "unconfirmed")

    with caplog.at_level(logging.DEBUG, logger="jobnavigator"):
        ok(person.get(SUBS))
        ok(person.get(f"{SUBS}/{unsure.id}"))
        ok(person.post(f"{SUBS}/{queued.id}/cancel"))
        ok(person.post(f"{SUBS}/{unsure.id}/result", json={"received": True}))
        ok(person.post(f"{SUBS}/{unsure.id}/error-mark"))
        ok(person.post(f"{SENDING}/stop"))
        ok(person.post(f"{SENDING}/resume"))

    for secret in (COMPANY, TITLE, ANSWER):
        assert secret not in caplog.text
    assert MISSING not in caplog.text
