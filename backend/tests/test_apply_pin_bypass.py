"""automatic-application T10: no way around the PIN (AC-34, ADR-0006).

A program cannot set, change or remove a PIN. A Tailored CV or a Cover Letter that an
application package refers to opens only for a browser with a live apply unlock. ROUTES
lists each route of the app that touches these documents; a new route must go into it.
"""
import asyncio
import inspect
import io
import json
import logging
import re
import uuid
import zipfile
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import event

from backend.accounts import auth as A
from backend.models.db import (
    Application, CoverLetter, Resume, Setting, TracerLink)
from backend.tests import apply_fixtures as fx
from backend.tests.r4_support import API_KEY, account_token, client  # noqa: F401 (fixture)
from backend.tests.test_apply_unlock import (  # noqa: F401 (fixtures)
    _unlock, browser, open_install)
from backend.tests.test_mt_auth import _member, _set_pin, owner  # noqa: F401 (fixture)

OWNER_PIN = "9999"
MEMBER_PIN = "1111"
CV_SECRET = "SECRETCV7f3a"
LETTER_SECRET = "SECRETLETTER9c1e"
SECRETS = (CV_SECRET, LETTER_SECRET)


# ── data ─────────────────────────────────────────────────────────────────────

def _cv_data(marker):
    return {"header": {"name": "Jordan Example",
                       "contact_items": [{"text": "Site", "url": "https://example.test/me"}]},
            "summary": f"{marker} builds reliable backend services for large teams.",
            "experience": [], "skills": {}}


def _letter_data(marker):
    return {"header": {"name": "Jordan Example", "contact_items": []}, "greeting": "Dear Team,",
            "body_paragraphs": [f"{marker} is the reason to write."], "closing": "Sincerely,",
            "signature": "Jordan"}


def _report(marker):
    """The full scoring quotes lines of the CV."""
    return {"summary": f"{marker} fits.", "requirement_mapping": [
        {"requirement": "Python", "cv_match": f"{marker} builds services"}]}


def _add(db, row):
    db.add(row)
    db.commit()
    return row


def _documents(db, cv_marker=CV_SECRET, letter_marker=LETTER_SECRET, master=None):
    """One job with a Tailored CV, a Cover Letter and the package that refers to both."""
    master = master or _add(db, Resume(name="Master", is_base=True, template="inter",
                                       json_data=_cv_data("MASTERTEXT")))
    job = fx.make_job(db, description="We need a backend developer. " * 20)
    cv = _add(db, Resume(name="Master → Example", is_base=False, parent_id=master.id,
                         job_id=job.id, template="inter", json_data=_cv_data(cv_marker)))
    letter = _add(db, CoverLetter(name="Example letter", job_id=job.id, resume_id=cv.id,
                                  json_data=_letter_data(letter_marker)))
    package = fx.make_package(db, job, resume_id=cv.id, cover_letter_id=letter.id)
    job.scoring_report = {"Tailored": _report(cv_marker), str(master.id): _report("MASTERLINE")}
    app_row = _add(db, Application(job_id=job.id, status="applied"))
    for token, owner_key, row, marker in (("cv", "resume_id", cv, cv_marker),
                                          ("cl", "cover_letter_id", letter, letter_marker)):
        _add(db, TracerLink(token=f"{token}{uuid.uuid4().hex[:6]}", source_label="Site",
                            destination_url=f"https://example.test/{marker}", **{owner_key: row.id}))
    return SimpleNamespace(master=str(master.id), cv=str(cv.id), letter=str(letter.id),
                           job=str(job.id), app=str(app_row.id), package=str(package.id),
                           master_row=master)


@pytest.fixture
def docs(test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    test_db.add_all([Setting(key="cv_tailor_prompt", value="p {resume_json} {job_description}"),
                     Setting(key="cover_letter_prompt", value="p {resume_json} {job_description}")])
    test_db.commit()
    return _documents(test_db)


@pytest.fixture(autouse=True)
def _fake_pdf(monkeypatch):
    """No Chromium: the "PDF" holds the rendered HTML."""
    async def render(html, **options):
        return b"%PDF-1.4 " + html.encode()

    for module in ("backend.api.routes_resumes", "backend.api.routes_cover_letters"):
        monkeypatch.setattr(f"{module}._render_pdf", render)


@pytest.fixture
def runs(monkeypatch):
    """Record the background runs that a route starts, and start none."""
    started = []

    def launch(job_type, func, **kwargs):
        started.append(job_type)
        return str(uuid.uuid4())

    for module in ("backend.job_monitor", "backend.api.routes_resumes",
                   "backend.api.routes_cover_letters"):
        monkeypatch.setattr(f"{module}.launch_background", launch)
    return started


# ── callers ──────────────────────────────────────────────────────────────────

def _cookie(value=None):
    return {"Cookie": f"jn_session={API_KEY}" + (f"; jn_account={value}" if value else "")}


def _signed_in(c, account_id, pin):
    """The locked jn_account value of a browser that selected this account."""
    c.cookies.clear()
    r = c.post("/api/auth/switch", json={"account_id": str(account_id), "pin": pin},
               headers=_cookie())
    assert r.status_code == 200, r.text
    c.cookies.clear()
    return r.cookies.get("jn_account")


def _open(c, account_id, pin=OWNER_PIN):
    """The jn_account value of a browser with a live apply unlock."""
    value = _signed_in(c, account_id, pin)
    r = _unlock(c, pin, headers=_cookie(value))
    assert r.status_code == 200, r.text
    c.cookies.clear()
    return r.cookies.get("jn_account")


PROGRAMS = ("api_key", "account_token", "both", "api_key_with_unlock")
LOCKED = ("locked_browser", "password_session")


def _headers(c, who, account_id, pin=OWNER_PIN):
    c.cookies.clear()
    if who == "api_key":
        return {"X-API-Key": API_KEY}
    if who == "account_token":
        return {**_cookie(), "X-Account-Token": account_token(account_id)}
    if who == "both":
        return {"X-API-Key": API_KEY, "X-Account-Token": account_token(account_id)}
    if who == "api_key_with_unlock":
        return {**_cookie(_open(c, account_id, pin)), "X-API-Key": API_KEY}
    if who == "locked_browser":
        return _cookie(_signed_in(c, account_id, pin))
    if who == "unlocked_browser":
        return _cookie(_open(c, account_id, pin))
    return _cookie()   # password_session: a one-account install needs no account cookie


def _code_for(who):
    return "apply.human_only" if who in PROGRAMS else "apply.pin_required"


# ── the table of the routes ──────────────────────────────────────────────────

CONTENT = "content"   # gives the document, or makes a new one from it: unlock only
EDIT = "edit"         # changes it and gives it back: unlock only
DELETE = "delete"     # removes it: not for a program
LIST = "list"         # gives rows that stay without the content of such a document
NONE = "none"         # gives and changes no content of such a document

# (method, route path): (kind, requests). A request is (path, body) from the documents.
ROUTES = {
    ("GET", "/api/resumes/{resume_id}"): (CONTENT, [lambda d: (f"/api/resumes/{d.cv}", None)]),
    ("GET", "/api/resumes/{resume_id}/preview"): (
        CONTENT, [lambda d: (f"/api/resumes/{d.cv}/preview", None)]),
    ("GET", "/api/resumes/{resume_id}/pdf"): (
        CONTENT, [lambda d: (f"/api/resumes/{d.cv}/pdf", None)]),
    ("GET", "/api/resumes/{resume_id}/docx"): (
        CONTENT, [lambda d: (f"/api/resumes/{d.cv}/docx", None)]),
    ("GET", "/api/resumes/{resume_id}/tracer-stats"): (
        CONTENT, [lambda d: (f"/api/resumes/{d.cv}/tracer-stats", None)]),
    ("POST", "/api/resumes/{resume_id}/score-check"): (   # its report quotes the CV
        CONTENT, [lambda d: (f"/api/resumes/{d.cv}/score-check", {"depth": "full"})]),
    ("GET", "/api/cover-letters/{cl_id}"): (
        CONTENT, [lambda d: (f"/api/cover-letters/{d.letter}", None)]),
    ("GET", "/api/cover-letters/{cl_id}/pdf"): (
        CONTENT, [lambda d: (f"/api/cover-letters/{d.letter}/pdf", None)]),
    ("GET", "/api/cover-letters/{cl_id}/tracer-stats"): (
        CONTENT, [lambda d: (f"/api/cover-letters/{d.letter}/tracer-stats", None)]),
    ("POST", "/api/auth/download-link"): (
        CONTENT, [lambda d: ("/api/auth/download-link", {"resume_id": d.cv}),
                  lambda d: ("/api/auth/download-link", {"cover_letter_id": d.letter})]),
    ("POST", "/api/resumes/copy"): (
        CONTENT, [lambda d: ("/api/resumes/copy", {"base_resume_id": d.cv, "job_id": d.job})]),
    ("POST", "/api/resumes/tailor"): (
        CONTENT, [lambda d: ("/api/resumes/tailor", {"base_resume_id": d.cv, "job_id": d.job})]),
    ("POST", "/api/cover-letters/generate"): (
        CONTENT, [lambda d: ("/api/cover-letters/generate", {"resume_id": d.cv, "job_id": d.job}),
                  lambda d: ("/api/cover-letters/generate",   # rewrites the letter
                             {"resume_id": d.master, "job_id": d.job,
                              "cover_letter_id": d.letter})]),
    ("POST", "/api/generate-batches"): (
        CONTENT, [lambda d: ("/api/generate-batches",
                             {"job_ids": [d.job], "base_resume_id": d.cv})]),
    ("PATCH", "/api/resumes/{resume_id}"): (
        EDIT, [lambda d: (f"/api/resumes/{d.cv}", {"json_data": _cv_data("REPLACED")}),
               lambda d: (f"/api/resumes/{d.cv}", {"name": "Renamed"}),
               lambda d: (f"/api/resumes/{d.cv}", {"is_base": True})]),
    ("PATCH", "/api/cover-letters/{cl_id}"): (
        EDIT, [lambda d: (f"/api/cover-letters/{d.letter}",
                          {"json_data": _letter_data("REPLACED")}),
               lambda d: (f"/api/cover-letters/{d.letter}", {"name": "Renamed"})]),
    ("DELETE", "/api/resumes/{resume_id}"): (
        DELETE, [lambda d: (f"/api/resumes/{d.cv}", None),
                 lambda d: (f"/api/resumes/{d.master}", None)]),   # also deletes the copy
    ("DELETE", "/api/cover-letters/{cl_id}"): (
        DELETE, [lambda d: (f"/api/cover-letters/{d.letter}", None)]),
    ("GET", "/api/resumes"): (LIST, [lambda d: ("/api/resumes", None),
                                     lambda d: (f"/api/resumes?job_id={d.job}", None)]),
    ("GET", "/api/resumes/shelf"): (LIST, [lambda d: ("/api/resumes/shelf", None)]),
    ("GET", "/api/cover-letters"): (LIST, [lambda d: ("/api/cover-letters", None)]),
    ("GET", "/api/applications"): (LIST, [lambda d: ("/api/applications", None)]),
    ("GET", "/api/applications/{app_id}/prep"): (
        LIST, [lambda d: (f"/api/applications/{d.app}/prep", None)]),
    ("GET", "/api/jobs"): (LIST, [lambda d: ("/api/jobs", None)]),
    ("GET", "/api/jobs/{job_id}"): (LIST, [lambda d: (f"/api/jobs/{d.job}", None)]),
    ("GET", "/api/accounts/{account_id}/export"): (LIST, []),   # the export tests below
}

# Routes that name a résumé or a letter in their code but give and change no content.
# The Application routes: the detail has its own PIN tests (test_apply_routes_applications.py),
# and the contract permits the draft edit without the PIN (updateApplicationDraft).
# The decision routes and the PDF of a copy need the PIN (test_apply_routes_decisions.py).
_NO_CONTENT = """
GET /api/resumes/templates
GET /api/cover-letters/templates
POST /api/resumes
POST /api/resumes/import-pdf
POST /api/cover-letters
POST /api/persona/import
PATCH /api/jobs/{job_id}
GET /api/apply/master-cvs
POST /api/apply/master-cvs/{resume_id}/confirmation
GET /api/apply/applications
POST /api/apply/applications
GET /api/apply/applications/{package_id}
PATCH /api/apply/applications/{package_id}
POST /api/apply/applications/{package_id}/prepare
POST /api/apply/applications/{package_id}/approval
POST /api/apply/applications/{package_id}/questions/{question_id}/answer
POST /api/apply/applications/{package_id}/facts/{fact_id}/confirmation
POST /api/apply/applications/{package_id}/withdraw
POST /api/apply/applications/{package_id}/manual-submission
DELETE /api/apply/applications/{package_id}/copies
GET /api/apply/snapshots/{snapshot_id}/documents/{document}
GET /api/apply/submissions/{submission_id}
GET /api/stats/score-distribution
"""
ROUTES.update({tuple(line.split()): (NONE, []) for line in _NO_CONTENT.split("\n") if line})

_DOCUMENT_CODE = re.compile(
    r"\b(Resume|CoverLetter|resume_id|cover_letter_id|build_export|json_data)\b")
_DOCUMENT_PATH = re.compile(r"/(resumes|cover-letters)\b|\{(resume_id|cl_id|cover_letter_id)\}")


def _app_routes():
    from backend.main import app
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods - {"HEAD", "OPTIONS"}:
                yield method, route


def _cases(*kinds):
    return [pytest.param(key, index, id=f"{key[0]} {key[1]} #{index}")
            for key, (kind, requests) in ROUTES.items() if kind in kinds
            for index in range(len(requests))]


def _send(c, docs, key, index, headers):
    path, body = ROUTES[key][1][index](docs)
    return c.request(key[0], path, headers=headers, **({} if body is None else {"json": body}))


def _refused(r, code):
    assert r.status_code == 403, f"expected 403 {code}, got {r.status_code}: {r.text[:300]}"
    assert r.json()["code"] == code, r.text
    assert r.json()["message"], "the refusal names the reason"
    _no_secret(r)


def _no_secret(r):
    for marker in SECRETS:
        assert marker not in r.text, f"document content in the reply: {r.text[:300]}"


def _state(db):
    """Each stored document, to show that a refused request changed nothing."""
    db.expire_all()
    return sorted([("cv", str(r.id), r.name, r.is_base, json.dumps(r.json_data, sort_keys=True))
                   for r in db.query(Resume).all()]
                  + [("cl", str(r.id), r.name, str(r.resume_id),
                      json.dumps(r.json_data, sort_keys=True))
                     for r in db.query(CoverLetter).all()])


def test_each_document_route_is_in_the_table(client):
    found = {(method, route.path) for method, route in _app_routes()
             if _DOCUMENT_PATH.search(route.path)
             or _DOCUMENT_CODE.search(inspect.getsource(route.endpoint))}
    assert not found - set(ROUTES), f"add these routes to ROUTES: {sorted(found - set(ROUTES))}"
    stale = set(ROUTES) - {(method, route.path) for method, route in _app_routes()}
    assert not stale, f"ROUTES names routes that the app does not have: {sorted(stale)}"


# ── without an unlock ────────────────────────────────────────────────────────

@pytest.mark.parametrize("who", PROGRAMS + LOCKED)
@pytest.mark.parametrize("key, index", _cases(CONTENT, EDIT))
def test_document_of_a_package_is_refused(browser, test_db, owner, docs, runs, caplog,
                                          key, index, who):
    headers = _headers(browser, who, owner.id)
    before = _state(test_db)
    with caplog.at_level(logging.DEBUG, logger="jobnavigator"):
        r = _send(browser, docs, key, index, headers)
    _refused(r, _code_for(who))
    assert _state(test_db) == before and not runs, "a refusal changes and starts nothing"
    assert not any(marker in caplog.text for marker in SECRETS), "no content in the log"


def _with_spaces(docs):
    """The routes remove the spaces around an id, so the guard must read it in the same way."""
    return SimpleNamespace(**{name: f" {value} " if isinstance(value, str) else value
                              for name, value in vars(docs).items()})


@pytest.mark.parametrize("who", ["both", "locked_browser"])
@pytest.mark.parametrize("key, index", _cases(CONTENT, EDIT, DELETE))
def test_spaces_around_the_id_open_nothing(browser, test_db, owner, docs, runs, key, index, who):
    headers = _headers(browser, who, owner.id)
    before = _state(test_db)
    r = _send(browser, _with_spaces(docs), key, index, headers)
    assert r.status_code >= 400, f"{r.status_code}: {r.text[:300]}"
    _no_secret(r)
    assert _state(test_db) == before and not runs


@pytest.mark.parametrize("who", PROGRAMS)
@pytest.mark.parametrize("key, index", _cases(DELETE))
def test_program_cannot_delete_it(browser, test_db, owner, docs, key, index, who):
    headers = _headers(browser, who, owner.id)
    before = _state(test_db)
    _refused(_send(browser, docs, key, index, headers), "apply.human_only")
    assert _state(test_db) == before


@pytest.mark.parametrize("who", ["both", "locked_browser"])
@pytest.mark.parametrize("key, index", _cases(CONTENT))
def test_account_without_a_pin_cannot_open_it(browser, test_db, owner, docs, runs,
                                              key, index, who):
    _set_pin(test_db, owner, None)
    browser.cookies.clear()
    headers = (_cookie() if who == "locked_browser"
               else {"X-API-Key": API_KEY, "X-Account-Token": account_token(owner.id)})
    _refused(_send(browser, docs, key, index, headers),
             "apply.pin_not_set" if who == "locked_browser" else "apply.human_only")


@pytest.mark.parametrize("path", ["/api/resumes/{d.cv}", "/api/resumes/{d.cv}/pdf",
                                  "/api/cover-letters/{d.letter}/pdf"])
def test_install_without_a_password_is_no_way_in(open_install, test_db, owner, docs, path):
    path = path.format(d=docs)
    r = open_install.get(path)
    assert r.status_code == 403, f"{r.status_code}: {r.text[:300]}"
    _no_secret(r)


@pytest.mark.parametrize("field, path", [("resume_id", "/api/resumes/{}/pdf"),
                                         ("cover_letter_id", "/api/cover-letters/{}/pdf")])
def test_signed_link_does_not_open_it(browser, test_db, owner, field, path):
    """A link from before the package existed does not open the document afterwards."""
    _set_pin(test_db, owner, OWNER_PIN)
    job = fx.make_job(test_db)
    model, data = ((Resume, _cv_data(CV_SECRET)) if field == "resume_id"
                   else (CoverLetter, _letter_data(LETTER_SECRET)))
    row = _add(test_db, model(name="Doc", job_id=job.id, json_data=data,
                              **({"is_base": False, "template": "inter"}
                                 if model is Resume else {})))
    programs = {"X-API-Key": API_KEY, "X-Account-Token": account_token(owner.id)}
    r = browser.post("/api/auth/download-link", json={field: str(row.id)}, headers=programs)
    assert r.status_code == 200, r.text
    link = r.json()["path"]
    assert link.startswith(path.format(row.id))
    browser.cookies.clear()
    assert browser.get(link).status_code == 200

    fx.make_package(test_db, job, **{field: row.id})
    r = browser.get(link)
    assert r.status_code == 403, f"{r.status_code}: {r.text[:300]}"
    _no_secret(r)


@pytest.mark.parametrize("sent", ["both", "api_key", "unlocked_cookie"])
def test_mcp_cannot_reach_it(browser, test_db, owner, docs, runs, sent):
    from mcp.server.mcpserver.exceptions import ToolError
    from backend import mcp_server

    token = account_token(owner.id)
    headers = {"both": {"x-api-key": API_KEY, "x-account-token": token},
               "api_key": {"x-api-key": API_KEY},
               "unlocked_cookie": {"cookie": _cookie(_open(browser, owner.id))["Cookie"]}}[sent]
    before = _state(test_db)
    for key, (kind, requests) in ROUTES.items():
        if kind not in (CONTENT, EDIT, DELETE):
            continue
        for build in requests:
            path, body = build(docs)
            with pytest.raises(ToolError, match="apply.human_only"):
                asyncio.run(mcp_server._request(SimpleNamespace(headers=headers), key[0], path,
                                                body=body))
    assert _state(test_db) == before and not runs


# ── lists ────────────────────────────────────────────────────────────────────

# The interview preparation, and the scoring report of a job
_LISTS_WITH_CV_TEXT = ("/api/applications/{app_id}/prep", "/api/jobs", "/api/jobs/{job_id}")


@pytest.mark.parametrize("who", ["both", "locked_browser", "unlocked_browser"])
@pytest.mark.parametrize("key, index", _cases(LIST))
def test_list_has_no_content(browser, test_db, owner, docs, key, index, who):
    r = _send(browser, docs, key, index, _headers(browser, who, owner.id))
    if key[1] in _LISTS_WITH_CV_TEXT and who == "unlocked_browser":
        assert CV_SECRET in r.text, "the person with an unlock keeps the résumé in the text"
        return
    if key[1].endswith("/prep"):
        assert r.status_code in (200, 403), r.text
    else:
        assert r.status_code == 200, r.text
    _no_secret(r)


@pytest.mark.parametrize("path, field", [("/api/resumes", "cv"), ("/api/cover-letters", "letter")])
def test_list_keeps_the_row(browser, test_db, owner, docs, path, field):
    r = browser.get(path, headers=_headers(browser, "both", owner.id))
    assert getattr(docs, field) in {row["id"] for row in r.json()}


@pytest.mark.parametrize("path", ["/api/jobs", "/api/jobs/{job}"])
def test_scoring_report_of_a_package_cv_needs_an_unlock(browser, test_db, owner, docs, path):
    path = path.format(job=docs.job)
    locked = browser.get(path, headers=_headers(browser, "both", owner.id))
    assert "MASTERLINE" in locked.text, "the report of the Master CV stays"
    _no_secret(locked)
    opened = browser.get(path, headers=_headers(browser, "unlocked_browser", owner.id))
    assert CV_SECRET in opened.text


@pytest.mark.parametrize("scored_with", ["Tailored", None])
def test_a_flat_scoring_report_of_a_package_cv_is_hidden(browser, test_db, owner, docs,
                                                         scored_with):
    from backend.models.db import Job
    job = test_db.query(Job).filter(Job.id == uuid.UUID(docs.job)).one()
    job.best_cv = "Tailored"
    job.scoring_report = {**_report(CV_SECRET),
                          **({"scored_with": scored_with} if scored_with else {})}
    test_db.commit()
    headers = _headers(browser, "both", owner.id)
    _no_secret(browser.get(f"/api/jobs/{docs.job}", headers=headers))
    assert CV_SECRET not in _export(browser, owner.id, headers)["jobs.json"]


def test_scoring_report_without_a_package_stays(client, test_db, owner, docs):
    job = fx.make_job(test_db, scoring_report={"Tailored": _report("OWNLINE")})
    assert "OWNLINE" in client.get(f"/api/jobs/{job.id}").text


def _export(c, account_id, headers):
    r = c.get(f"/api/accounts/{account_id}/export", headers=headers)
    assert r.status_code == 200, r.text[:300]
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        return {name: zf.read(name).decode() for name in zf.namelist()}


def _ids(files, name):
    return {uuid.UUID(row["id"]) for row in json.loads(files[name])}


@pytest.mark.parametrize("who", ["both", "api_key_with_unlock", "locked_browser"])
def test_account_export_has_the_rows_without_the_content(browser, test_db, owner, docs, who):
    files = _export(browser, owner.id, _headers(browser, who, owner.id))
    assert uuid.UUID(docs.cv) in _ids(files, "resumes.json")
    assert uuid.UUID(docs.letter) in _ids(files, "cover_letters.json")
    for name, text in files.items():
        for marker in SECRETS:
            assert marker not in text, f"document content in {name}"
    assert "MASTERTEXT" in files["resumes.json"], "the Master CV stays in the export"


def test_account_export_with_an_unlock_is_complete(browser, test_db, owner, docs):
    files = _export(browser, owner.id, _headers(browser, "unlocked_browser", owner.id))
    assert CV_SECRET in files["resumes.json"]
    assert LETTER_SECRET in files["cover_letters.json"]


@pytest.mark.parametrize("path", ["/api/resumes", "/api/resumes/shelf", "/api/cover-letters",
                                  "/api/jobs", "export"])
def test_no_query_for_each_row(browser, test_db, owner, docs, path):
    import backend.models.db as db_mod
    headers = _headers(browser, "locked_browser", owner.id)
    url = f"/api/accounts/{owner.id}/export" if path == "export" else path
    seen = []

    def count(*args):
        seen.append(args[2])

    def queries():
        assert browser.get(url, headers=headers).status_code == 200   # warm the caches
        seen.clear()
        event.listen(db_mod.engine, "before_cursor_execute", count)
        try:
            assert browser.get(url, headers=headers).status_code == 200
        finally:
            event.remove(db_mod.engine, "before_cursor_execute", count)
        return len(seen)

    _documents(test_db, master=docs.master_row)   # some lists have a query for two or more rows
    one = queries()
    for _ in range(5):
        _documents(test_db, master=docs.master_row)
    assert queries() == one


# ── what keeps its behavior ──────────────────────────────────────────────────

@pytest.mark.parametrize("key, index", _cases(CONTENT, EDIT, DELETE))
def test_browser_with_an_unlock_can_use_it(browser, test_db, owner, docs, runs, key, index):
    r = _send(browser, docs, key, index, _headers(browser, "unlocked_browser", owner.id))
    assert r.status_code in (200, 201, 202), f"{r.status_code}: {r.text[:300]}"


@pytest.mark.parametrize("path", ["/api/resumes/{cv}", "/api/resumes/{cv}/preview",
                                  "/api/resumes/{cv}/pdf", "/api/cover-letters/{letter}",
                                  "/api/cover-letters/{letter}/pdf", "/api/resumes/{master}"])
def test_document_without_a_package_stays_open_to_a_program(client, test_db, owner, docs, path):
    """Also the Master CV, although a package refers to a copy of it."""
    job = fx.make_job(test_db)
    cv = _add(test_db, Resume(name="Own", is_base=False, job_id=job.id, template="inter",
                              json_data=_cv_data("OWNCV")))
    letter = _add(test_db, CoverLetter(name="Own letter", job_id=job.id,
                                       json_data=_letter_data("OWNLETTER")))
    r = client.get(path.format(cv=cv.id, letter=letter.id, master=docs.master))
    assert r.status_code == 200, r.text[:300]


def test_master_cv_that_a_package_names_stays_open(client, test_db, owner, docs):
    fx.make_package(test_db, fx.make_job(test_db), resume_id=uuid.UUID(docs.master))
    assert client.get(f"/api/resumes/{docs.master}").status_code == 200
    r = client.patch(f"/api/resumes/{docs.master}", json={"name": "Master 2"})
    assert r.status_code == 200, r.text


def test_background_scoring_still_reads_it(client, test_db, owner, docs, monkeypatch):
    from backend.api.routes_resumes import _score_resume_impl
    from backend.models.db import Job

    async def score(job, cv_texts, **kwargs):
        assert CV_SECRET in cv_texts["Tailored"]
        return {"scores": {"Tailored": 80}}

    monkeypatch.setattr("backend.analyzer.cv_scorer.score_job_sync", score)
    asyncio.run(_score_resume_impl(docs.cv, "light"))
    test_db.expire_all()
    assert test_db.query(Job).filter(Job.id == uuid.UUID(docs.job)).one().cv_scores["Tailored"] == 80


def test_batch_of_a_program_does_not_rewrite_the_letter(client, test_db, owner, docs,
                                                        monkeypatch):
    """The batch rewrites the newest letter of a job. A letter of a package is not it."""
    from backend.analyzer import cover_letter_generator as gen
    from backend.tests.test_generate_batch import _wait

    async def fake_tailor(prompt, system, max_tokens):
        return {"text": '{"summary":"tailored"}', "usage": {}}

    async def fake_letter(prompt, system, max_tokens=1500, cached_prefix=None):
        return {"text": '{"greeting":"Dear Team,","body_paragraphs":["REPLACED","P2","P3"],'
                        '"closing":"Sincerely,","signature":"Jordan"}', "usage": {}}

    monkeypatch.setattr("backend.analyzer.llm_client.call_cv_tailor_llm", fake_tailor)
    monkeypatch.setattr(gen, "call_cover_letter_llm", fake_letter)
    monkeypatch.setattr("backend.api.routes_resumes._tailoring_semaphore", None, raising=False)
    _add(test_db, Setting(key="tailor_auto_quick_score", value="off"))

    r = client.post("/api/generate-batches",
                    json={"job_ids": [docs.job], "base_resume_id": docs.master})
    if r.status_code == 202:
        _wait(client, r.json()["batch_id"])
    else:
        _refused(r, "apply.human_only")
    test_db.expire_all()
    letter = test_db.query(CoverLetter).filter(CoverLetter.id == uuid.UUID(docs.letter)).one()
    assert letter.json_data == _letter_data(LETTER_SECRET)


# ── another account ──────────────────────────────────────────────────────────

@pytest.fixture
def member_docs(test_db, owner, docs):
    from backend.accounts.context import use_account
    member = _member(test_db, pin=MEMBER_PIN)
    with use_account(member.id):
        theirs = _documents(test_db, "SECRETCVmember", "SECRETLETTERmember")
    return member, theirs


@pytest.mark.parametrize("who", ["both", "locked_browser", "unlocked_browser"])
@pytest.mark.parametrize("key, index", _cases(CONTENT, EDIT, DELETE))
def test_document_of_another_account_does_not_exist(browser, test_db, owner, member_docs, runs,
                                                    key, index, who):
    _, theirs = member_docs
    missing = SimpleNamespace(**{name: str(uuid.uuid4())
                                 for name in ("master", "cv", "letter", "job", "app")})
    headers = _headers(browser, who, owner.id)
    got = _send(browser, theirs, key, index, headers)
    expected = _send(browser, missing, key, index, headers)
    assert (got.status_code, got.text) == (expected.status_code, expected.text)
    assert got.status_code != 403
    for marker in ("SECRETCVmember", "SECRETLETTERmember"):
        assert marker not in got.text


def test_member_opens_own_document_with_the_own_unlock_only(browser, test_db, owner, member_docs):
    member, theirs = member_docs
    path = f"/api/resumes/{theirs.cv}"
    _refused(browser.get(path, headers=_headers(browser, "both", member.id)), "apply.human_only")
    _refused(browser.get(path, headers=_headers(browser, "locked_browser", member.id,
                                                MEMBER_PIN)), "apply.pin_required")
    r = browser.get(path, headers=_headers(browser, "unlocked_browser", member.id, MEMBER_PIN))
    assert r.status_code == 200 and "SECRETCVmember" in r.text, r.text


def test_owner_reset_of_a_pin_opens_nothing(browser, test_db, owner, member_docs):
    member, theirs = member_docs
    member_id = str(member.id)
    member_cookie = _open(browser, member_id, MEMBER_PIN)
    owner_cookie = _open(browser, owner.id)

    r = browser.patch(f"/api/accounts/{member_id}", json={"pin": "5555"},
                      headers=_cookie(owner_cookie))
    assert r.status_code == 200, r.text
    assert "jn_account" not in r.headers.get("set-cookie", "")

    path = f"/api/resumes/{theirs.cv}"
    browser.cookies.clear()
    assert browser.get(path, headers=_cookie(owner_cookie)).status_code == 404
    assert browser.get(path, headers=_cookie(member_cookie)).status_code == 401
    files = _export(browser, member_id, _cookie(owner_cookie))
    for name, text in files.items():
        assert "SECRETCVmember" not in text and "SECRETLETTERmember" not in text, name


def test_pin_change_ends_the_access(browser, test_db, owner, docs):
    before = _open(browser, owner.id)
    path = f"/api/resumes/{docs.cv}"
    assert browser.get(path, headers=_cookie(before)).status_code == 200
    r = browser.patch(f"/api/accounts/{owner.id}",
                      json={"pin": "4321", "current_pin": OWNER_PIN}, headers=_cookie(before))
    assert r.status_code == 200, r.text
    after = r.cookies.get("jn_account")
    browser.cookies.clear()
    assert browser.get(path, headers=_cookie(before)).status_code == 401
    _refused(browser.get(path, headers=_cookie(after)), "apply.pin_required")


# ── the PIN itself ───────────────────────────────────────────────────────────

@pytest.fixture
def two_accounts(test_db, owner):
    return {"own": owner, "member": _member(test_db, pin=MEMBER_PIN)}


def _hash(db, account):
    db.expire_all()
    db.refresh(account)
    return account.pin_hash


@pytest.mark.parametrize("who", ["both", "account_token", "api_key_with_unlock"])
def test_program_cannot_make_an_account_with_a_pin(browser, test_db, owner, who):
    from backend.models.db import Account
    _set_pin(test_db, owner, OWNER_PIN)
    headers = _headers(browser, who, owner.id)
    r = browser.post("/api/accounts", json={"name": "New", "pin": "2468"}, headers=headers)
    _refused(r, "apply.human_only")
    assert test_db.query(Account).filter(Account.name == "New").count() == 0
    r = browser.post("/api/accounts", json={"name": "New"}, headers=headers)
    assert r.status_code == 201, r.text


CHANGES = {"set": (None, "2468"), "change": (OWNER_PIN, "2468"), "remove": (OWNER_PIN, None),
           "remove_empty": (OWNER_PIN, "")}


@pytest.mark.parametrize("who", PROGRAMS)
@pytest.mark.parametrize("target", ["own", "member"])
@pytest.mark.parametrize("change", CHANGES)
def test_program_cannot_change_a_pin(browser, test_db, owner, two_accounts, change, target, who):
    old, new = CHANGES[change]
    account = two_accounts[target]
    _set_pin(test_db, account, old)
    if who == "api_key_with_unlock":
        _set_pin(test_db, owner, old or OWNER_PIN)
        if target == "own":
            old = old or OWNER_PIN
    owner_pin = OWNER_PIN if owner.pin_hash else None
    headers = _headers(browser, who, owner.id, owner_pin)
    if who == "api_key":   # one account is not enough here: name the owner's session
        headers = {**_cookie(_signed_in(browser, owner.id, owner_pin)), **headers}
    before = _hash(test_db, account)

    r = browser.patch(f"/api/accounts/{account.id}",
                      json={"pin": new, "current_pin": old, "name": "Changed by a program"},
                      headers=headers)

    _refused(r, "apply.human_only")
    assert _hash(test_db, account) == before
    assert account.name != "Changed by a program", "a refusal changes nothing"


@pytest.mark.parametrize("sent", ["both", "api_key", "unlocked_cookie"])
def test_mcp_cannot_change_a_pin(browser, test_db, owner, sent):
    from mcp.server.mcpserver.exceptions import ToolError
    from backend import mcp_server

    _set_pin(test_db, owner, OWNER_PIN)
    token = account_token(owner.id)
    headers = {"both": {"x-api-key": API_KEY, "x-account-token": token},
               "api_key": {"x-api-key": API_KEY},
               "unlocked_cookie": {"cookie": _cookie(_open(browser, owner.id))["Cookie"]}}[sent]
    before = _hash(test_db, owner)
    for new in ("2468", None):
        with pytest.raises(ToolError, match="apply.human_only"):
            asyncio.run(mcp_server._request(
                SimpleNamespace(headers=headers), "PATCH", f"/api/accounts/{owner.id}",
                body={"pin": new, "current_pin": OWNER_PIN}))
    assert _hash(test_db, owner) == before


def test_program_keeps_the_other_fields(client, test_db, owner):
    r = client.patch(f"/api/accounts/{owner.id}", json={"name": "New name", "color": "#8a5cd6"})
    assert r.status_code == 200, r.text


def test_dashboard_sets_changes_and_removes_the_pin(browser, test_db, owner):
    for body in ({"pin": "1357"}, {"pin": "2468", "current_pin": "1357"},
                 {"pin": None, "current_pin": "2468"}):
        r = browser.patch(f"/api/accounts/{owner.id}", json=body)
        assert r.status_code == 200, r.text
    assert _hash(test_db, owner) is None


def test_dashboard_without_a_password_sets_the_first_pin(open_install, test_db, owner):
    r = open_install.patch(f"/api/accounts/{owner.id}", json={"pin": "1357"})
    assert r.status_code == 200, r.text
    assert A.verify_pin("1357", _hash(test_db, owner))
