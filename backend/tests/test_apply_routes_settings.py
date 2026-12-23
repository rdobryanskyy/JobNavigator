"""automatic-application T30: the routes of the Blocklist, Verified Answers and sources.

The expected fields and codes are those of openapi.yaml (tags blocklist, verified-answers,
sources). Each human-only route is tested for the refusals of `require_human`.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from backend.models.db import (
    AnswerPhrasing, ApplicationPackage, BlocklistEntry, Company, CompanyConfirmation, Resume,
    Submission, VerifiedAnswer,
)
from backend.tests import apply_fixtures as fx
from backend.tests.r4_support import API_KEY, client  # noqa: F401 (fixture)
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)
from backend.tests.test_apply_unlock import (  # noqa: F401 (fixtures)
    _refused, _unlock, browser, open_install)
from backend.tests.test_mt_auth import _set_pin, owner  # noqa: F401 (fixture)

PIN = "9999"
NOBODY = str(uuid.uuid4())
OLD_HASH = "0" * 64
BLOCKLIST, EMPLOYER = "/api/apply/blocklist", "/api/apply/current-employer"
ANSWERS, CVS, COMPANIES = (f"/api/apply/{name}" for name in
                           ("verified-answers", "master-cvs", "companies"))
HUMAN_ONLY = [
    ("GET", BLOCKLIST, None), ("POST", BLOCKLIST, {"name": "Sample AG", "kind": "other"}),
    ("DELETE", f"{BLOCKLIST}/{NOBODY}", None), ("PUT", EMPLOYER, {"no_current_employer": True}),
    ("GET", ANSWERS, None), ("POST", ANSWERS, {"kind": "salary", "value": "60000"}),
    ("PATCH", f"{ANSWERS}/{NOBODY}", {"value": "yes"}), ("DELETE", f"{ANSWERS}/{NOBODY}", None),
    ("POST", f"{CVS}/{NOBODY}/confirmation", {"content_hash": OLD_HASH}),
    ("POST", f"{COMPANIES}/{NOBODY}/confirmation", {"content_hash": OLD_HASH})]
ANSWER_FIELDS = {"id", "kind", "country", "value", "origin", "confirmed_at", "expires_at",
                 "phrasings", "created_at", "updated_at"}


@pytest.fixture
def person(browser, test_db, owner):
    """A browser of the owner with a live unlock."""
    _set_pin(test_db, owner, PIN)
    r = _unlock(browser, PIN)
    assert r.status_code == 200, r.text
    browser.cookies.set("jn_account", r.cookies["jn_account"])
    return browser


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def _error(r, status, code, field=None):
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"code", "message", "details"} and body["code"] == code
    assert body["message"]
    if field:
        assert body["details"] == {"field": field}
    return body


def _add(db, row):
    db.add(row)
    db.commit()
    return row


def _cv(db, **kw):
    return _add(db, Resume(**{"name": "CV", "is_base": True, "json_data": {"summary": "x"}, **kw}))


def _company(db, **kw):
    return _add(db, Company(**{"name": "Example GmbH", "scrape_urls": ["https://jobs.example.test"],
                               **kw}))


def _entry(db, name, kind="other", **kw):
    from backend.apply.domain.companies import company_key
    return _add(db, BlocklistEntry(name=name, name_key=company_key(name), kind=kind, **kw))


# ── PIN (AC-33) ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("method,path,body", HUMAN_ONLY)
def test_a_human_only_route_needs_the_pin(browser, test_db, owner, method, path, body):
    kw = {"json": body} if body else {}
    _refused(browser.request(method, path, **kw), "apply.pin_not_set")
    _set_pin(test_db, owner, PIN)
    _refused(browser.request(method, path, **kw), "apply.pin_required")
    browser.cookies.set("jn_account", _unlock(browser, PIN).cookies["jn_account"])
    _refused(browser.request(method, path, headers={"X-API-Key": API_KEY}, **kw),
             "apply.human_only")
    assert test_db.query(BlocklistEntry).count() + test_db.query(VerifiedAnswer).count() == 0


def test_no_session_is_refused_for_each_route(client):
    client.headers.pop("X-API-Key", None)
    client.cookies.clear()
    for method, path, body in [*HUMAN_ONLY, ("GET", CVS, None), ("GET", COMPANIES, None)]:
        assert client.request(method, path, json=body).status_code == 401, (method, path)


def test_a_wrong_body_without_the_pin_says_only_pin_required(browser, test_db, owner):
    _set_pin(test_db, owner, PIN)
    _refused(browser.post(ANSWERS, json={"kind": "x"}), "apply.pin_required")


# ── pages ────────────────────────────────────────────────────────────────────

def _five(db, kind):
    """Five rows in their order; the last three have one time, or names with an equal start."""
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    times = [start, start + timedelta(hours=1)] + [start + timedelta(hours=2)] * 3
    names = ["A", "Firma Ä", *(f"Long name of a company with the number {n}" for n in range(3))]
    make = {"blocklist": lambda n, t: _entry(db, f"Firm {n}", created_at=t),
            "answers": lambda n, t: fx.make_verified_answer(db, kind="fact", country=None,
                                                            value=f"v{n}", created_at=t),
            "cv": lambda n, t: _cv(db, name=names[n]),
            "company": lambda n, t: _company(db, name=names[n])}[kind]
    return [str(make(n, t).id) for n, t in enumerate(times)]


@pytest.mark.parametrize("path,kind,key", [
    (BLOCKLIST, "blocklist", "id"), (ANSWERS, "answers", "id"), (CVS, "cv", "resume_id"),
    (COMPANIES, "company", "company_id")])
def test_pages_go_forward_and_back_without_gaps(person, test_db, path, kind, key):
    ids = _five(test_db, kind)
    seen, pages, after = [], [], None
    while True:
        page = _ok(person.get(path, params={"limit": 2, **({"after": after} if after else {})}))
        assert page["has_prev"] is bool(after)
        pages.append([item[key] for item in page["items"]])
        seen += pages[-1]
        after = page["next_cursor"]
        assert page["has_next"] is bool(after)
        if not after:
            break
        assert len(after) <= 200
        last = after
    assert [len(p) for p in pages] == [2, 2, 1] and seen[:2] == ids[:2] and sorted(seen) == sorted(ids)
    back = _ok(person.get(path, params={"limit": 2, "before": last}))
    assert [item[key] for item in back["items"]] == seen[1:3]
    assert back["has_next"] and back["has_prev"]


@pytest.mark.parametrize("path", [BLOCKLIST, ANSWERS, CVS, COMPANIES])
@pytest.mark.parametrize("params,field", [
    ({"limit": 0}, "limit"), ({"limit": 101}, "limit"), ({"after": "%%%"}, "after"),
    ({"before": "YWJj"}, "before"), ({"after": "é"}, "after"), ({"after": "x" * 201}, "after")])
def test_a_wrong_page_value_is_refused(person, path, params, field):
    _error(person.get(path, params=params), 422, "apply.invalid_value", field)


def test_two_cursors_are_refused(person, test_db):
    _five(test_db, "blocklist")
    cursor = _ok(person.get(BLOCKLIST, params={"limit": 2}))["next_cursor"]
    _error(person.get(BLOCKLIST, params={"after": cursor, "before": cursor}),
           422, "apply.invalid_value", "before")


# ── Blocklist (AC-17) ────────────────────────────────────────────────────────

def test_add_list_and_delete_a_blocklist_entry(person, test_db):
    created = _ok(person.post(BLOCKLIST, json={"name": " Sample AG ", "kind": "other"}), 201)
    assert set(created) == {"id", "name", "kind", "created_at"}
    assert (created["name"], created["kind"]) == ("Sample AG", "other")
    page = _ok(person.get(BLOCKLIST))
    assert page == {"items": [created], "has_next": False, "has_prev": False, "next_cursor": None,
                    "no_current_employer_confirmed_at": None}
    _add(test_db, CompanyConfirmation(blocklist_entry_id=uuid.UUID(created["id"]),
                                      company_key="sample two"))
    r = person.delete(f"{BLOCKLIST}/{created['id']}")
    assert r.status_code == 204 and not r.content
    assert test_db.query(BlocklistEntry).count() + test_db.query(CompanyConfirmation).count() == 0


def test_the_same_company_with_another_legal_form_is_a_duplicate(person):
    _ok(person.post(BLOCKLIST, json={"name": "Sample AG", "kind": "other"}), 201)
    _error(person.post(BLOCKLIST, json={"name": "SAMPLE GmbH", "kind": "related"}),
           409, "apply.blocklist_duplicate")


@pytest.mark.parametrize("body,field", [
    ({"name": "", "kind": "other"}, "name"), ({"name": "  ", "kind": "other"}, "name"),
    ({"name": "GmbH", "kind": "other"}, "name"), ({"name": "A\x00B", "kind": "other"}, "name"),
    ({"name": "Sample AG", "kind": "current_employer"}, "kind"), ({"kind": "other"}, "name"),
    ({"name": "Sample AG", "kind": "other", "id": NOBODY}, "id")])
def test_a_wrong_blocklist_entry_is_refused(person, body, field):
    _error(person.post(BLOCKLIST, json=body), 422, "apply.invalid_value", field)


@pytest.mark.parametrize("path,code", [
    (f"{BLOCKLIST}/%s", "apply.blocklist_entry_not_found"), (f"{ANSWERS}/%s", "apply.answer_not_found")])
@pytest.mark.parametrize("row_id", [NOBODY, "abc"])
def test_a_delete_of_no_row_is_404(person, path, code, row_id):
    _error(person.delete(path % row_id), 404, code)


# ── Current employer (AC-18) ─────────────────────────────────────────────────

def test_name_the_employer_and_then_confirm_that_there_is_none(person):
    state = _ok(person.put(EMPLOYER, json={"name": "Example GmbH", "related": ["Example Holding SE"]}))
    assert set(state) == {"current_employer", "related", "no_current_employer_confirmed_at"}
    assert state["current_employer"]["name"] == "Example GmbH"
    assert state["current_employer"]["kind"] == "current_employer"
    assert [(e["name"], e["kind"]) for e in state["related"]] == [("Example Holding SE", "related")]
    assert state["no_current_employer_confirmed_at"] is None

    state = _ok(person.put(EMPLOYER, json={"no_current_employer": True}))
    assert state["current_employer"] is None and len(state["related"]) == 1
    assert state["no_current_employer_confirmed_at"]
    assert (_ok(person.get(BLOCKLIST))["no_current_employer_confirmed_at"]
            == state["no_current_employer_confirmed_at"])


@pytest.mark.parametrize("body,field", [
    ({}, "name"), ({"name": "AG"}, "name"), ({"name": "Example GmbH", "related": ["GmbH"]}, "related"),
    ({"name": "Example GmbH", "related": [""]}, "related"),
    ({"no_current_employer": False}, "no_current_employer"),
    ({"name": "Example GmbH", "no_current_employer": True}, "no_current_employer")])
def test_a_wrong_employer_changes_nothing(person, test_db, body, field):
    _error(person.put(EMPLOYER, json=body), 422, "apply.invalid_value", field)
    assert test_db.query(BlocklistEntry).count() == 0


# ── Verified Answers ─────────────────────────────────────────────────────────

def test_create_list_and_filter_answers(person):
    permit = _ok(person.post(ANSWERS, json={"kind": "work_permit", "country": "DE", "value": "yes"}), 201)
    assert set(permit) == ANSWER_FIELDS
    assert (permit["country"], permit["value"], permit["origin"], permit["phrasings"],
            permit["expires_at"]) == ("DE", "yes", "job_seeker", [], None)
    salary = _ok(person.post(ANSWERS, json={"kind": "salary", "value": "60000"}), 201)
    age = datetime.fromisoformat(salary["expires_at"]) - datetime.fromisoformat(salary["confirmed_at"])
    assert age == timedelta(days=90)
    assert _ok(person.get(ANSWERS))["items"] == [permit, salary]
    assert _ok(person.get(ANSWERS, params={"kind": "salary"}))["items"] == [salary]
    assert _ok(person.get(ANSWERS, params={"country": "DE"}))["items"] == [permit]
    for params in ({"kind": "x"}, {"country": "de"}):
        _error(person.get(ANSWERS, params=params), 422, "apply.invalid_value", *params)


def test_a_second_answer_of_one_kind_and_country_is_refused(person):
    first = _ok(person.post(ANSWERS, json={"kind": "work_permit", "country": "DE", "value": "yes"}), 201)
    body = _error(person.post(ANSWERS, json={"kind": "work_permit", "country": "DE", "value": "no"}),
                  409, "apply.answer_exists")
    assert body["details"] == {"verified_answer_id": first["id"]}
    _ok(person.post(ANSWERS, json={"kind": "work_permit", "country": "AT", "value": "no"}), 201)


@pytest.mark.parametrize("body,field", [
    ({"kind": "work_permit", "value": "yes"}, "country"),
    ({"kind": "visa_sponsorship_now", "country": None, "value": "no"}, "country"),
    ({"kind": "work_permit", "country": "Germany", "value": "yes"}, "country"),
    ({"kind": "salary", "value": " "}, "value"), ({"kind": "salary"}, "value"),
    ({"kind": "salary", "value": "1\x00"}, "value"), ({"kind": "x", "value": "y"}, "kind"),
    ({"kind": "salary", "value": "1", "origin": "persona_copy"}, "origin")])
def test_a_wrong_answer_is_refused_without_its_value(person, body, field):
    reply = person.post(ANSWERS, json=body)
    _error(reply, 422, "apply.invalid_value", field)


def _used_answer(db):
    """An answer that a queued Submission uses."""
    answer = fx.make_verified_answer(db)
    used = [{"question_id": "q1", "text": "Do you have a work permit for Germany?", "required": True,
             "options": [], "kind": "work_permit", "country": "DE", "value": "yes",
             "source": "verified_answer", "verified_answer_id": str(answer.id)}]
    package = fx.make_package(db, fx.make_job(db), answers=used, open_items=[], status="approved")
    submission = fx.make_submission(db, package, fx.make_snapshot(db, package, answers=used))
    return answer, submission


@pytest.mark.parametrize("change", ["delete", "patch"])
def test_a_removed_or_changed_answer_cancels_the_queue(person, test_db, change):
    answer, submission = _used_answer(test_db)
    url, submission_id = f"{ANSWERS}/{answer.id}", submission.id
    if change == "delete":
        reply = _ok(person.delete(url))
        assert reply["answer"] is None
    else:
        reply = _ok(person.patch(url, json={"value": "no"}))
        assert reply["answer"]["value"] == "no" and set(reply["answer"]) == ANSWER_FIELDS
        assert len(reply["answer"]["phrasings"]) == 1
        assert set(reply["answer"]["phrasings"][0]) == {"id", "text", "lang"}
    assert reply["cancelled_submission_ids"] == [str(submission_id)]
    test_db.expire_all()
    row = test_db.query(Submission).filter(Submission.id == submission_id).one()
    assert (row.status, row.reason_code) == ("cancelled", "answer_removed")
    assert test_db.query(ApplicationPackage).one().status == "needs_input"
    if change == "delete":
        assert test_db.query(VerifiedAnswer).count() + test_db.query(AnswerPhrasing).count() == 0


def test_the_same_value_is_a_new_confirmation_and_cancels_nothing(person, test_db):
    old = datetime.now(timezone.utc) - timedelta(days=80)
    answer = fx.make_verified_answer(test_db, kind="salary", country=None, value="60000",
                                     confirmed_at=old)
    reply = _ok(person.patch(f"{ANSWERS}/{answer.id}", json={"value": "60000"}))
    assert reply["cancelled_submission_ids"] == []
    assert datetime.fromisoformat(reply["answer"]["confirmed_at"]) > old + timedelta(days=79)


@pytest.mark.parametrize("row_id", [NOBODY, "abc"])
def test_a_change_of_no_answer_is_404(person, row_id):
    _error(person.patch(f"{ANSWERS}/{row_id}", json={"value": "x"}), 404, "apply.answer_not_found")


def test_an_empty_change_is_refused(person, test_db):
    answer = fx.make_verified_answer(test_db)
    _error(person.patch(f"{ANSWERS}/{answer.id}", json={"value": ""}),
           422, "apply.invalid_value", "value")


# ── Sources (AC-35, AC-36) ───────────────────────────────────────────────────

def test_only_one_master_cv_is_confirmed(person, test_db):
    first, second = _cv(test_db, name="First"), _cv(test_db, name="Second", json_data={"summary": "y"})
    _cv(test_db, name="Tailored", is_base=False)
    items = _ok(person.get(CVS))["items"]
    assert [i["name"] for i in items] == ["First", "Second"]
    assert set(items[0]) == {"resume_id", "name", "content_hash", "confirmed", "confirmed_at"}
    for item in items:
        reply = _ok(person.post(f"{CVS}/{item['resume_id']}/confirmation",
                                json={"content_hash": item["content_hash"]}))
        assert reply["confirmed"] is True and reply["confirmed_at"]
    assert [i["confirmed"] for i in _ok(person.get(CVS))["items"]] == [False, True]
    assert {str(first.id), str(second.id)} == {i["resume_id"] for i in items}


SOURCES = [(CVS, _cv, "/api/resumes", {"json_data": {"summary": "new"}}, "master_cv", "resume_id"),
           (COMPANIES, _company, "/api/companies", {"scrape_urls": ["https://b.test"]}, "company",
            "company_id")]


@pytest.mark.parametrize("path,make,edit,change,name,key", SOURCES)
def test_a_change_cancels_the_confirmation_and_the_old_hash_is_refused(
        person, test_db, path, make, edit, change, name, key):
    row_id = str(make(test_db).id)
    old = _ok(person.get(path))["items"][0]
    assert old[key] == row_id and old["confirmed"] is False
    url = f"{path}/{row_id}/confirmation"
    confirmed = _ok(person.post(url, json={"content_hash": old["content_hash"]}))
    assert confirmed["confirmed"] is True and set(confirmed) == set(old)
    _ok(person.patch(f"{edit}/{row_id}", json=change))
    now = _ok(person.get(path))["items"][0]
    assert now["confirmed"] is False and now["content_hash"] != old["content_hash"]
    _error(person.post(url, json={"content_hash": old["content_hash"]}), 409, "apply.content_changed")
    _error(person.post(url, json={"content_hash": "x"}), 422, "apply.invalid_value", "content_hash")


@pytest.mark.parametrize("path,code", [(CVS, "apply.master_cv_not_found"),
                                       (COMPANIES, "apply.company_not_found")])
@pytest.mark.parametrize("row_id", [NOBODY, "abc"])
def test_a_confirmation_of_no_row_is_404(person, path, code, row_id):
    _error(person.post(f"{path}/{row_id}/confirmation", json={"content_hash": OLD_HASH}), 404, code)


def test_a_tailored_cv_cannot_be_the_master_cv(person, test_db):
    from backend.apply.sources import cv_hash
    cv = _cv(test_db, is_base=False)
    _error(person.post(f"{CVS}/{cv.id}/confirmation", json={"content_hash": cv_hash(cv)}),
           404, "apply.master_cv_not_found")


def test_a_company_shows_the_links_that_the_person_confirms(client, test_db):
    _company(test_db, scrape_urls=None)
    item = _ok(client.get(COMPANIES))["items"][0]
    assert item["scrape_urls"] == [] and item["confirmed_at"] is None
    assert set(item) == {"company_id", "name", "scrape_urls", "content_hash", "confirmed",
                         "confirmed_at"}


# ── No other way to write a confirmation (ADR-0006) ──────────────────────────

CONFIRMATION = {"master_confirmed_hash": OLD_HASH, "apply_confirmed_hash": OLD_HASH,
                "master_confirmed_at": "2026-12-23T08:00:00Z",
                "apply_confirmed_at": "2026-12-23T08:00:00Z"}


def _confirmations(db):
    db.expire_all()
    return {value for row in db.query(Resume).all()
            for value in (row.master_confirmed_hash, row.master_confirmed_at)} | {
        value for row in db.query(Company).all()
        for value in (row.apply_confirmed_hash, row.apply_confirmed_at)}


def test_the_other_routes_cannot_write_a_confirmation(client, test_db, monkeypatch):
    monkeypatch.setattr("backend.api.routes_companies._fire_h1b_async", lambda *_: None)
    cv, company = _cv(test_db), _company(test_db)
    content = {"summary": "x"}
    for method, path, body in [
            ("PATCH", f"/api/resumes/{cv.id}", {"name": "New"}),
            ("PATCH", f"/api/companies/{company.id}", {"notes": "New"}),
            ("POST", "/api/resumes", {"name": "Two", "is_base": True, "json_data": content}),
            ("POST", "/api/companies", {"name": "Two GmbH", "scrape_urls": []})]:
        r = client.request(method, path, json={**body, **CONFIRMATION})
        assert r.status_code < 500, r.text
        assert _confirmations(test_db) == {None}, (method, path)
    assert test_db.query(Resume).filter(Resume.name == "New").count() == 1
    assert test_db.query(Company).filter(Company.notes == "New").count() == 1


def test_a_copy_for_a_job_has_no_confirmation(person, test_db):
    from backend.apply.sources import confirm_master_cv, cv_hash
    cv, job = _cv(test_db), fx.make_job(test_db)
    confirm_master_cv(test_db, cv.id, cv_hash(cv))
    test_db.commit()
    r = person.post("/api/resumes/copy",
                    json={"base_resume_id": str(cv.id), "job_id": str(job.id)})
    copy = test_db.query(Resume).filter(Resume.id == uuid.UUID(_ok(r)["id"])).one()
    assert copy.master_confirmed_hash is None and copy.master_confirmed_at is None


def test_an_mcp_tool_cannot_confirm(person, test_db):
    from backend.accounts.auth import MCP_HEADER
    cv = _cv(test_db)
    r = person.post(f"{CVS}/{cv.id}/confirmation", json={"content_hash": OLD_HASH},
                    headers={MCP_HEADER: "1"})
    _refused(r, "apply.human_only")
    assert _confirmations(test_db) == {None}


# ── Another account (AC-22) ──────────────────────────────────────────────────

def test_a_row_of_another_account_does_not_exist(person, stranger):
    with stranger() as session:
        ids = {BLOCKLIST: _entry(session, "Secret AG").id,
               ANSWERS: fx.make_verified_answer(session).id,
               CVS: _cv(session).id, COMPANIES: _company(session).id}
        ids = {path: str(row_id) for path, row_id in ids.items()}
    for path in ids:
        assert _ok(person.get(path))["items"] == [], path
    _error(person.delete(f"{BLOCKLIST}/{ids[BLOCKLIST]}"), 404, "apply.blocklist_entry_not_found")
    _error(person.delete(f"{ANSWERS}/{ids[ANSWERS]}"), 404, "apply.answer_not_found")
    _error(person.patch(f"{ANSWERS}/{ids[ANSWERS]}", json={"value": "no"}), 404,
           "apply.answer_not_found")
    for path, code in ((CVS, "apply.master_cv_not_found"), (COMPANIES, "apply.company_not_found")):
        _error(person.post(f"{path}/{ids[path]}/confirmation", json={"content_hash": OLD_HASH}),
               404, code)
    with stranger() as session:
        assert session.query(BlocklistEntry).count() + session.query(VerifiedAnswer).count() == 2
