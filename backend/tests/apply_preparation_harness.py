"""Harness of the T16 tests: invented vacancies and forms, a fake model, vacancy, render and web.

Contract of backend.apply.preparation that the T16 tests fix:
  async request_preparation(db, job_id, *, form_url=None, company=None) -> (package, created)
      Saves the package and, if there is a form, the request to read it. No model call.
      documents.NoMasterCV, sources.FormUrlNotAllowed, repo.NotFound: no package.
  async prepare_again(db, package_id, *, form_url=None, company=None) -> package   (AC-37)
      repo.InvalidState outside needs_input, ready, handoff and withdrawn.
  async continue_preparation(db, package_id, *, read_vacancy=None, render=None)
      One step of a `preparing` package. It does nothing while the worker reads the form.
      `read_vacancy` default: backend.apply.vacancy.read_vacancy. `render`: as create_snapshot.
  async continue_waiting(*, read_vacancy=None, render=None)
      All `preparing` packages of all accounts, for example after a restart or `content_changed`.
  async resume_paused(*, read_vacancy=None, render=None)
      All `paused` packages of all accounts.
The worker reads the form: `finish_read` does its work here.
"""
import asyncio
import copy
import importlib
import json
import socket
from datetime import timedelta

import httpx

from backend.accounts import context as mt
from backend.analyzer import llm_client as L
from backend.apply import repo, repo_settings
from backend.tests.apply_fixtures import make_job
from backend.tests.test_apply_documents import (
    CONTROL, ENGLISH_JOB, _master, _Model, _reply,
)
from backend.tests.test_apply_documents import CLOUD_CALLS
from backend.seed import DEFAULT_SETTINGS
from backend.tests.r4_support import set_setting

GH_URL = "https://boards.greenhouse.io/acme-test/jobs/1234567"
NEW_GH_URL = "https://boards.greenhouse.io/acme-test/jobs/7654321"
PERSONIO_URL = "https://acme-test.jobs.personio.de/job/1"
CAREER_URL = "https://careers.example.test/openings/42"
VISA = "Do you need visa sponsorship for Germany?"
WHY = "Why do you want to work with us?"
SALARY = "What is your salary expectation?"
LICENCE = "Do you have a driving licence?"
VACANCY = "Invented vacancy. We build invented interfaces with Python for invented customers."
_PUBLIC_IP = "93.184.216.34"


def preparation():
    return importlib.import_module("backend.apply.preparation")


def models():
    return importlib.import_module("backend.models.db")


def question(question_id, text="", *, required=True, options=()):
    return {"question_id": question_id, "text": text or question_id, "required": required,
            "options": list(options)}


def consent(consent_id, text, required):
    return {"consent_id": consent_id, "text": text, "required": required}


def structure(*extra, why=WHY, consents=None):
    if consents is None:
        consents = [consent("c_processing", "Consent to process your personal data.", None)]
    return {"questions": [question("resume", "Resume/CV"),
                          question("cover_letter", "Cover Letter", required=False),
                          question("question_1001", VISA, options=("Yes", "No")),
                          question("question_1003", why), *extra],
            "consents": consents}


class Vacancy:
    """`read_vacancy` of one test."""

    def __init__(self, state="open", text=VACANCY):
        self.answer = (state, text if state == "open" else None)
        self.urls = []

    async def __call__(self, url):
        self.urls.append(url)
        return self.answer


class Render:
    """PDF files without Chromium. `error` ends the next renders."""

    def __init__(self):
        self.calls, self.error, self.on_call = 0, None, None

    async def __call__(self, html, **_options):
        self.calls += 1
        if self.on_call:
            self.on_call()
        if self.error:
            raise self.error
        return b"%PDF-1.4 " + str(len(html)).encode()


class HookModel(_Model):
    """The fake model of T15 with an action during a call: `during[call number] = action`."""

    def __init__(self):
        super().__init__()
        self.during = {}
        self.text = json.dumps(_reply(answers=[
            {"question_id": "question_1003", "answer": CONTROL, "source_ref": None}]))

    async def ollama(self, prompt, system, model, max_tokens, effort=""):
        result = await super().ollama(prompt, system, model, max_tokens, effort)
        action = self.during.get(len(self.calls))
        if action:
            action()
        return result

    def set_reply(self, **changes):
        changes.setdefault("answers", [
            {"question_id": "question_1003", "answer": CONTROL, "source_ref": None}])
        self.text = json.dumps(_reply(**changes))


def install_model(monkeypatch, db) -> HookModel:
    fake = HookModel()
    monkeypatch.setattr(L, "_call_ollama", fake.ollama)
    for name in CLOUD_CALLS:
        monkeypatch.setattr(L, name, fake.refuse(name))
    set_setting(db, "llm_provider", "ollama")
    set_setting(db, "llm_model", "llama3")
    for key in ("cv_tailor_prompt", "cover_letter_prompt"):
        set_setting(db, key, DEFAULT_SETTINGS[key][0])
    return fake


def confirm_systems(monkeypatch, *systems):
    """A test confirms the terms of use. The production list stays empty."""
    value = frozenset(systems)
    for name in ("backend.apply.adapters.base", "backend.apply.adapters",
                 "backend.apply.preparation"):
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError:
            continue   # the test fails later with its own reason
        if hasattr(module, "CONFIRMED_SYSTEMS"):
            monkeypatch.setattr(module, "CONFIRMED_SYSTEMS", value)


class Web:
    """Invented pages for each httpx request. No request leaves the machine.

    `pages[url] = (status, body)` or `(status, body, headers)`, or an exception. An absent URL
    gives 404. The URL has the host name, not the pinned address.
    """

    def __init__(self):
        self.pages, self.requests = {}, []

    async def handle(self, request):
        host = request.headers.get("host", request.url.host)
        url = f"{request.url.scheme}://{host}{request.url.raw_path.decode()}"
        self.requests.append(url)
        page = self.pages.get(url) or self.pages.get(url.split("?")[0]) or (404, "Not Found")
        if isinstance(page, Exception):
            raise page
        status, body, headers = (*page, {})[:3]
        if isinstance(body, dict):
            body, headers = json.dumps(body), {"content-type": "application/json"}
        headers = {"content-type": "text/html; charset=utf-8", **headers}
        return httpx.Response(status, headers=headers, stream=httpx.ByteStream(body.encode()),
                              request=request)


def install_web(monkeypatch) -> Web:
    site, real = Web(), socket.getaddrinfo

    async def handle(_transport, request):
        return await site.handle(request)

    def resolve(host, port, *args, **kwargs):
        if str(host).endswith((".example.test", "greenhouse.io", "personio.de")):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (_PUBLIC_IP, port or 0))]
        if str(host).replace(".", "").isdigit():
            return real(host, port, *args, **kwargs)
        raise socket.gaierror(f"a test must not resolve {host}")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    return site


class Setup:
    """One account with a Master CV, a visa answer and the fakes."""

    def __init__(self, db, monkeypatch):
        self.db = db
        self.web = install_web(monkeypatch)
        self.model = install_model(monkeypatch, db)
        self.vacancy, self.render = Vacancy(), Render()
        confirm_systems(monkeypatch, "greenhouse", "personio")
        self.master = _master(db)
        self.visa = repo_settings.create_answer(
            db, kind="visa_sponsorship_now", country="DE", value="no", phrasing=VISA).id
        db.commit()

    def job(self, **values):
        defaults = {"source": "direct", "url": GH_URL, "company": "Example GmbH",
                    "title": "Backend Developer", "description": ENGLISH_JOB}
        return make_job(self.db, **{**defaults, **values})

    def board_job(self, **values):
        return self.job(**{"source": "linkedin", "url": "https://www.linkedin.com/jobs/view/1",
                           **values})

    async def request(self, job=None, **kw):
        package, created = await preparation().request_preparation(
            self.db, (job or self.job()).id, **kw)
        return package.id

    async def step(self, package_id):
        await preparation().continue_preparation(
            self.db, package_id, read_vacancy=self.vacancy, render=self.render)
        self.db.expire_all()

    async def waiting(self):
        with mt.no_account_context():
            await asyncio.wait_for(preparation().continue_waiting(
                read_vacancy=self.vacancy, render=self.render), 30)
        self.db.expire_all()

    async def resume(self):
        with mt.no_account_context():
            await asyncio.wait_for(preparation().resume_paused(
                read_vacancy=self.vacancy, render=self.render), 30)
        self.db.expire_all()

    def finish_read(self, package_id, form=None, reason=None):
        """The result of the worker (events.md `form_read_finished`)."""
        package = self.package(package_id)
        assert package.form_read_status == "requested", package.form_read_status
        package.form_read_attempts = 1
        package.form_read_status = "failed" if reason else "done"
        package.form_structure = None if reason else copy.deepcopy(form or structure())
        package.reason_code = reason
        self.db.commit()

    async def ready(self, job=None, form=None, **kw):
        """A package that is prepared to its end."""
        package_id = await self.request(job, **kw)
        self.finish_read(package_id, form)
        await self.step(package_id)
        return package_id

    def package(self, package_id):
        self.db.expire_all()
        return repo.get_package(self.db, package_id)

    def copies(self, package_id):
        self.db.expire_all()
        snapshot = models().PackageSnapshot
        return (self.db.query(snapshot).filter(snapshot.package_id == package_id)
                .order_by(snapshot.version).all())

    def tailored(self, job_id):
        """(ids of the Tailored CVs, ids of the Cover Letters) of a vacancy."""
        m = models()
        self.db.expire_all()
        cvs = self.db.query(m.Resume.id).filter(m.Resume.job_id == job_id,
                                                m.Resume.is_base.is_(False))
        letters = self.db.query(m.CoverLetter.id).filter(m.CoverLetter.job_id == job_id)
        return {row.id for row in cvs}, {row.id for row in letters}

    async def approve(self, package_id, sha256):
        approval = importlib.import_module("backend.apply.approval")

        async def check_link(_url):
            return "open", ""

        repo_settings.set_no_current_employer(self.db)
        self.db.commit()
        return await approval.approve(self.db, package_id, snapshot_sha256=sha256,
                                      check_link=check_link)

    async def cancel_for_change(self, package_id):
        """Approval, then the worker finds that the vacancy or the form changed (AC-05)."""
        submission = await self.approve(package_id, self.copies(package_id)[-1].sha256)
        repo.advance_submission(self.db, submission.id, "running")
        repo.advance_submission(self.db, submission.id, "cancelled",
                                reason_code="content_changed")


def by_id(items, key="question_id"):
    return {item[key]: item for item in items}


def open_items(package):
    return {(item["kind"], item["ref_id"]) for item in package.open_items}


def age_answer(db, answer_id, days=91):
    row = db.get(models().VerifiedAnswer, answer_id)
    row.confirmed_at = models().utcnow() - timedelta(days=days)
    db.commit()
