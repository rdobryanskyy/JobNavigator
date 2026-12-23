"""automatic-application T23: the worker sends one Submission and never clicks two times.

Sources: ADR-0002, sad.md Critical flows 1 and 2, events.md `submission_finished`, spec §5
(AC-03, AC-05, AC-06, AC-10, AC-15, AC-16, AC-17, AC-21, AC-30).

Contract that these tests fix:
  worker.Worker(..., read_vacancy=...)
      await read_vacancy(form_url) -> (state, text): ("open", text), ("closed", None) or
      ("unknown", None). It gives the vacancy text now. The worker compares
      normalize_text(text) with `job_text` of the copy.
  The questions and consents now are those of `adapter.read_form(form_url)`. The worker compares
      them with `answers` and `consents` of the copy. It does not use `form_text` for this.
  The worker opens `form_url` of the copy in browser.run_job, then calls fill, submit and
      recognize_confirmation. `cv_pdf` goes to the question "resume", `cover_letter_pdf` to
      "cover_letter".
  `clicking` goes through the connection of AdvisoryLock (`_conn`).

The adapter is the real Greenhouse adapter. Only its read of the form is from the test. Chromium
sends to the local form server only, which counts the applications. The PostgreSQL tests run only
when TEST_PG_URL names a temporary PostgreSQL 16.
"""
import asyncio
import logging
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import event, text

from backend.accounts import context as mt
from backend.apply import repo_settings, sending, submit_run
from backend.apply.adapters.base import AdapterError
from backend.apply.worker import AdvisoryLock
from backend.models import db as models
from backend.scraper._shared import url_safety
from backend.tests.apply_fixtures import make_apply_settings
from backend.tests.apply_form_server import FormServer
from backend.tests.apply_submit_harness import (
    VACANCY,
    Crash,
    Form,
    Lock,
    _as_owner,
    _block,
    _crash,
    _fail,
    _finished,
    _queue,
    _rows,
    _state,
    _tracker_rows,
    _work,
    pg_db,  # noqa: F401 (fixture)
)
from backend.tests.test_apply_adapter_greenhouse_submit import (
    CV_PDF,
    LETTER_PDF,
    _content,
)
from backend.tests.test_apply_worker_loop import NOW, Loop, _other_account

pytestmark = pytest.mark.chromium


@pytest.fixture(autouse=True, scope="module")
def _chromium_present():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        path = Path(playwright.chromium.executable_path)
    if not path.exists():
        pytest.skip("no local Chromium")


@pytest.fixture(autouse=True)
def _local_form_is_permitted(monkeypatch):
    """The URL guard refuses 127.0.0.1. Only the local form server gets an exception."""
    real = url_safety.resolve_public_http_url

    def resolve(url):
        return None if url.startswith("http://127.0.0.1:") else real(url)

    monkeypatch.setattr(url_safety, "resolve_public_http_url", resolve)
    monkeypatch.setattr("backend.apply.adapters.greenhouse._RESULT_TIMEOUT_MS", 2000)


@pytest.fixture
def make_site():
    sites = []

    def _make(**kwargs):
        sites.append(FormServer(**kwargs))
        return sites[-1]

    yield _make
    for one in sites:
        one.close()


@pytest.fixture
def site(make_site):
    return make_site()


# ── The send (AC-03) ─────────────────────────────────────────────────────────

async def test_approved_copy_is_sent_one_time_and_recorded(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form, seen = Form(), {}

    def look():
        row = _rows(submission_id)[0]
        seen.setdefault(form.steps[-1], (row.status, row.attempt, row.clicked_at is not None))

    for step in ("read_vacancy", "read_form", "fill", "submit"):
        form.on(step, look)

    await _work(form)

    assert len(site.applications) == 1
    received = site.applications[0]["files"]
    assert (received["resume"][2], received["cover_letter"][2]) == (CV_PDF, LETTER_PDF)
    # the attempt is saved before the form opens, and `clicking` before the click
    assert seen["read_vacancy"] == seen["read_form"] == seen["fill"] == ("running", 1, False)
    assert seen["submit"] == ("clicking", 1, True)

    submission, package = _rows(submission_id)
    assert _state(submission_id) == ("confirmed", None, "submitted")
    assert "INVENTED-42" in submission.confirmation_text
    assert submission.attempt == 1
    assert submission.started_at and submission.clicked_at and submission.finished_at
    assert (package.submitted_via, _tracker_rows()) == ("approval", 1)
    with models.SessionLocal() as db:
        assert db.get(models.ApplyWorkerState, 1).last_submission_finished_at is not None


async def test_layout_and_letter_case_of_the_vacancy_do_not_count(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.vacancy = ("open", f"<p>{VACANCY.upper()}</p>\n\n")

    await _work(form)

    assert len(site.applications) == 1
    assert _state(submission_id)[0] == "confirmed"


async def test_two_minutes_are_between_two_submissions(test_db, make_site):
    first_site, second_site = make_site(), make_site()
    first = _queue(test_db, first_site)
    second = _queue(test_db, second_site, minutes=1)
    test_db.close()
    loop, form, starts = Loop(rounds=200), Form(), []
    form.on("fill", lambda: starts.append(loop.now))

    await _work(form, loop=loop)

    assert [_state(i)[0] for i in (first, second)] == ["confirmed", "confirmed"]
    assert starts[1] - starts[0] >= timedelta(minutes=2)
    assert (len(first_site.applications), len(second_site.applications)) == (1, 1)


async def test_pause_holds_after_a_restart(test_db, site):
    test_db.add(models.ApplyWorkerState(
        id=1, last_submission_finished_at=NOW - timedelta(seconds=30)))
    test_db.commit()
    submission_id = _queue(test_db, site)
    test_db.close()

    await _work(Form())   # 15 s of the clock

    assert _state(submission_id)[0] == "queued"
    assert site.applications == []

    later = Loop()
    later.now = NOW + timedelta(minutes=2)
    await _work(Form(), loop=later)

    assert _state(submission_id)[0] == "confirmed"
    assert len(site.applications) == 1


# ── Checks before the start ──────────────────────────────────────────────────

def _expired(db, site):
    return _queue(db, site, approved_at=NOW - timedelta(hours=73))


def _blocked(db, site):
    _block(db)
    db.commit()
    return _queue(db, site)


def _similar(db, site):
    repo_settings.add_blocklist_entry(db, name="Exampel GmbH", kind="other")
    db.commit()
    return _queue(db, site)


def _wrong_copy(db, site):
    return _queue(db, site, snapshot={"sha256": "0" * 64})


def _other_hash(db, site):
    return _queue(db, site, snapshot_sha256="f" * 64)


def _over_the_limit(db, site):
    make_apply_settings(db, unattended_enabled_at=NOW - timedelta(hours=3), daily_limit=1)
    _finished(db, "confirmed", 30)
    return _queue(db, site, mode="unattended", approved_at=None)


@pytest.mark.parametrize("make,reason,status", [
    (_expired, "approval_expired", "ready"),
    (_blocked, "blocklist_match", "ready"),
    (_similar, "company_similar", "ready"),
    (_wrong_copy, "content_changed", "preparing"),
    (_other_hash, "content_changed", "preparing"),
    (_over_the_limit, "daily_limit_reached", "ready"),
], ids=["72-hours", "blocklist", "similar-company", "copy-hash", "approved-hash", "daily-limit"])
async def test_check_before_the_start_cancels_with_its_reason(test_db, site, make, reason, status):
    submission_id = make(test_db, site)
    test_db.close()
    form = Form()

    await _work(form)

    assert _state(submission_id) == ("cancelled", reason, status)
    assert site.requests == []
    assert form.count("fill") == 0


@pytest.mark.parametrize("reason,sent", [
    ("content_changed", 0), ("daily_limit_reached", 1)])
async def test_each_started_unattended_submission_decreases_the_limit(test_db, site, reason, sent):
    """AC-13. Only a row that the limit itself refused does not count."""
    make_apply_settings(test_db, unattended_enabled_at=NOW - timedelta(hours=3), daily_limit=1)
    _finished(test_db, "cancelled", 30, reason_code=reason)
    submission_id = _queue(test_db, site, mode="unattended", approved_at=None)
    test_db.close()

    await _work(Form())

    assert len(site.applications) == sent
    assert _state(submission_id)[0] == ("confirmed" if sent else "cancelled")


async def test_confirmed_different_company_is_sent(test_db, site):
    entry = repo_settings.add_blocklist_entry(test_db, name="Exampel GmbH", kind="other")
    repo_settings.confirm_different_company(test_db, entry.id, "Example GmbH")
    test_db.commit()
    submission_id = _queue(test_db, site)
    test_db.close()

    await _work(Form())

    assert _state(submission_id)[0] == "confirmed"


async def test_unattended_submission_is_sent_while_the_mode_is_on(test_db, site):
    make_apply_settings(test_db, unattended_enabled_at=NOW - timedelta(hours=3), daily_limit=1)
    submission_id = _queue(test_db, site, mode="unattended", approved_at=None)
    test_db.close()

    await _work(Form())

    assert _state(submission_id) == ("confirmed", None, "submitted")
    assert _rows(submission_id)[1].submitted_via == "unattended"
    assert len(site.applications) == 1


async def test_row_that_cannot_start_does_not_hold_the_queue(test_db, make_site):
    """A stopped account keeps its Approval in the queue. Mode off: no unattended send."""
    stopped_site, off_site, free_site = make_site(), make_site(), make_site()
    make_apply_settings(test_db, sending_stopped_at=NOW - timedelta(hours=2))
    stopped = _queue(test_db, stopped_site)
    with mt.use_account(_other_account(test_db)):
        off = _queue(test_db, off_site, minutes=1, mode="unattended", approved_at=None)
        free = _queue(test_db, free_site, minutes=2)
    test_db.close()

    await _work(Form())

    assert _state(stopped)[0] == "queued"
    assert _state(off)[0] != "confirmed"
    assert _state(free)[0] == "confirmed"
    assert stopped_site.requests == off_site.requests == []
    assert len(free_site.applications) == 1


# ── The vacancy and the form now (AC-05, AC-06) ──────────────────────────────

def _new_question(form):
    form.structure["questions"].append({"question_id": "question_2000", "text": "A new question?",
                                        "required": False, "options": []})


def _new_text(form):
    form.structure["questions"][0]["text"] = "Given name of your mother"


def _new_option(form):
    question = next(q for q in form.structure["questions"] if q["question_id"] == "question_1001")
    question["options"] = [*question["options"], "Maybe"]


def _new_consent(form):
    form.structure["consents"].append(
        {"consent_id": "gdpr_consent_given", "text": "A new consent.", "required": None})


def _new_consent_text(form):
    form.structure["consents"][0]["text"] = "We sell your data to partners."


def _new_vacancy_word(form):
    form.vacancy = ("open", VACANCY.replace("Python", "Java"))


@pytest.mark.parametrize("change", [
    _new_vacancy_word, _new_question, _new_text, _new_option, _new_consent, _new_consent_text,
])
async def test_changed_content_is_not_sent(test_db, site, change):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    change(form)

    await _work(form)

    assert _state(submission_id) == ("cancelled", "content_changed", "preparing")
    assert site.applications == []
    assert form.count("submit") == 0


async def test_closed_vacancy_is_not_sent(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.vacancy = ("closed", None)

    def gone():   # the API of a closed job gives no form
        raise AdapterError("form_unreadable")

    form.on("read_form", gone)

    await _work(form)

    assert _state(submission_id) == ("cancelled", "vacancy_closed", "closed")
    assert site.applications == []


async def test_unknown_vacancy_state_sends_nothing_and_does_not_close(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.vacancy = ("unknown", None)

    await _work(form)

    status, reason, package = _state(submission_id)
    assert (status, reason, package) == ("failed", "technical_failure", "handoff")
    assert site.applications == []


@pytest.mark.parametrize("name", ["resume", "cv"])
def test_each_form_system_gets_the_cv(name):
    """Greenhouse names the upload `resume`, Personio names it `cv`."""
    copy = {"answers": [{"question_id": name}], "consents": [], "cv_pdf": CV_PDF,
            "cover_letter_pdf": LETTER_PDF}

    assert submit_run._fill_content(copy)["files"] == {name: CV_PDF}


# ── The second check, directly before the click ──────────────────────────────

async def test_blocklist_is_checked_again_directly_before_the_click(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on("filled", _as_owner(submission_id, _block))

    await _work(form)

    assert form.count("filled") == 1   # the first check permitted the start
    assert form.count("submit") == 0
    assert site.applications == []
    assert _state(submission_id) == ("cancelled", "blocklist_match", "ready")
    assert _rows(submission_id)[0].clicked_at is None


async def test_stop_lets_the_running_submission_finish_and_starts_no_other(test_db, site):
    """AC-15 and ADR-0002: the queue keeps its Approvals."""
    submission_id = _queue(test_db, site)
    waiting = _queue(test_db, site, minutes=1)
    test_db.close()
    form = Form()
    form.on("filled", _as_owner(submission_id, sending.stop_sending))

    await _work(form)
    later = Loop()
    later.now += timedelta(minutes=10)   # the pause is over
    await _work(Form(), loop=later)

    assert _state(submission_id) == ("confirmed", None, "submitted")
    assert _state(waiting) == ("queued", None, "approved")
    assert len(site.applications) == 1


async def test_row_of_a_dead_worker_is_not_sent_after_a_stop(test_db, site):
    """Nobody runs this row now, and the Job Seeker stopped the sending in the meantime."""
    make_apply_settings(test_db, sending_stopped_at=NOW - timedelta(minutes=5))
    submission_id = _queue(test_db, site, status="running", attempt=1,
                           started_at=NOW - timedelta(hours=1))
    test_db.close()

    await _work(Form())

    assert site.requests == []
    assert _state(submission_id) == ("cancelled", "sending_stopped", "ready")


async def test_unattended_row_of_a_dead_worker_is_not_sent_while_the_mode_is_off(test_db, site):
    make_apply_settings(test_db, unattended_enabled_at=None)
    submission_id = _queue(test_db, site, mode="unattended", approved_at=None, status="running",
                           attempt=1, started_at=NOW - timedelta(hours=5))
    test_db.close()

    await _work(Form())

    assert site.requests == []
    assert _state(submission_id) == ("cancelled", "unattended_off", "ready")


async def test_lost_lock_before_the_click_does_not_click(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form, lock = Form(), Lock()
    form.on("filled", lambda: setattr(lock, "held", False))

    await _work(form, lock=lock)

    assert site.applications == []
    assert _rows(submission_id)[0].status == "running"

    await _work(Form())

    assert _state(submission_id)[0] == "confirmed"
    assert len(site.applications) == 1


# ── Failures before the click (AC-10, AC-30) ─────────────────────────────────


_TECHNICAL = [AdapterError("technical_failure"), RuntimeError("SecretText")]
_BEFORE_CLICK = ["read_vacancy", "read_form", "fill", "filled"]


@pytest.mark.parametrize("error", _TECHNICAL, ids=["adapter-error", "unexpected-error"])
@pytest.mark.parametrize("step", _BEFORE_CLICK)
async def test_one_technical_failure_gets_one_retry(test_db, site, step, error):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on(step, _fail(error, times=1))

    await _work(form)

    assert len(site.applications) == 1
    assert _state(submission_id) == ("confirmed", None, "submitted")
    assert _rows(submission_id)[0].attempt == 2


@pytest.mark.parametrize("step", _BEFORE_CLICK)
async def test_second_technical_failure_is_failed_with_a_handoff(test_db, site, step):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on(step, _fail(RuntimeError("boom")))

    await _work(form)

    assert form.count(step) == 2
    assert site.applications == []
    assert _state(submission_id) == ("failed", "technical_failure", "handoff")
    assert _rows(submission_id)[0].attempt == 2


@pytest.mark.parametrize("reason", ["captcha_required", "login_required",
                                    "form_structure_unknown", "value_rejected"])
async def test_obstacle_before_the_click_is_a_handoff_without_retry(test_db, site, reason):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on("fill", _fail(AdapterError(reason)))

    await _work(form)

    assert form.count("fill") == 1
    assert site.applications == []
    assert _state(submission_id) == ("handoff", reason, "handoff")


async def test_fill_that_does_not_end_is_failed_after_two_tries(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on("filled", lambda: asyncio.Event().wait())

    await _work(form, job_timeout=4)

    assert form.count("fill") == 2
    assert site.applications == []
    assert _state(submission_id) == ("failed", "technical_failure", "handoff")


@pytest.mark.parametrize("replies,state,attempt", [
    ([(503, "")], ("confirmed", None, "submitted"), 2),
    ([(429, ""), (503, "")], ("failed", "technical_failure", "handoff"), 2)])
async def test_error_answer_for_the_form_gets_one_retry(test_db, make_site, replies, state,
                                                        attempt):
    site = make_site(on_get=replies)
    submission_id = _queue(test_db, site)
    test_db.close()

    await _work(Form())

    assert _state(submission_id) == state
    assert _rows(submission_id)[0].attempt == attempt
    assert len(site.applications) == (state[0] == "confirmed")


async def test_redirect_to_a_different_host_gets_no_request_and_no_data(test_db, make_site):
    other = make_site()
    site = make_site(on_get=[(302, other.url())] * 2)
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()

    await _work(form)

    assert other.requests == [] and site.applications == []
    assert form.count("fill") == 0
    assert _state(submission_id) == ("handoff", "channel_unsupported", "handoff")


async def test_redirect_on_the_same_host_is_followed(test_db, make_site):
    site = make_site(on_get=[(302, "/moved")])
    submission_id = _queue(test_db, site)
    test_db.close()

    await _work(Form())

    assert _state(submission_id)[0] == "confirmed"
    assert len(site.applications) == 1


async def test_form_url_that_is_not_public_is_not_opened(test_db, site):
    url = "http://169.254.169.254/latest"
    submission_id = _queue(test_db, site, package={"form_url": url}, snapshot={"form_url": url})
    test_db.close()
    form = Form()

    await _work(form)

    assert form.count("fill") == 0
    assert _state(submission_id)[2] == "handoff"


# ── Failures after the click (AC-21) ─────────────────────────────────────────

async def _assert_unconfirmed(submission_id, site, applications=1):
    assert len(site.applications) == applications
    assert _state(submission_id) == ("unconfirmed", None, "unconfirmed")
    assert _rows(submission_id)[0].attempt == 1
    again = Form()
    await _work(again)   # a restart does not try again
    assert again.steps == []
    assert len(site.applications) == applications
    assert _state(submission_id)[0] == "unconfirmed"


@pytest.mark.parametrize("on_post", ["error_500", "error_page", "drop"])
async def test_unclear_answer_is_unconfirmed(test_db, make_site, on_post):
    site = make_site(on_post=on_post)
    submission_id = _queue(test_db, site)
    test_db.close()

    await _work(Form())

    await _assert_unconfirmed(submission_id, site)


@pytest.mark.parametrize("step", ["clicked", "recognize", "recognized"])
@pytest.mark.parametrize("error", [AdapterError("technical_failure"), RuntimeError("boom")],
                         ids=["adapter-error", "unexpected-error"])
async def test_error_after_the_click_is_unconfirmed(test_db, site, step, error):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()

    async def fail():
        while not site.applications:   # the browser can still send the request
            await asyncio.sleep(0.05)
        raise error

    form.on(step, fail)

    await _work(form)

    await _assert_unconfirmed(submission_id, site)


async def test_error_between_the_save_and_the_click_is_unconfirmed(test_db, site):
    """After `clicking`, the worker cannot know if the click occurred."""
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on("submit", _fail(RuntimeError("boom")))

    await _work(form)

    assert form.count("submit") == 1
    await _assert_unconfirmed(submission_id, site, applications=0)


@pytest.mark.parametrize("extra,reason", [
    ('<div class="g-recaptcha"></div>', "captcha_required"),
    ('<input type="password">', "login_required")])
async def test_obstacle_that_appears_after_the_fill_is_a_handoff(test_db, site, extra, reason):
    """`submit` finds it before the click, thus the employer got nothing (AC-10)."""
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on("submit", lambda: form.page.evaluate(
        "extra => document.body.insertAdjacentHTML('beforeend', extra)", extra))

    await _work(form)

    assert form.count("submit") == 1
    assert site.applications == []
    assert _state(submission_id) == ("handoff", reason, "handoff")


async def test_field_error_after_the_click_is_a_handoff_without_retry(test_db, make_site):
    site = make_site(on_post="reject")
    submission_id = _queue(test_db, site)
    test_db.close()

    await _work(Form())

    assert len(site.applications) == 1
    assert _state(submission_id) == ("handoff", "value_rejected", "handoff")


async def test_maximum_time_after_the_click_is_unconfirmed(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.on("recognized", lambda: asyncio.Event().wait())

    await _work(form, job_timeout=6)

    await _assert_unconfirmed(submission_id, site)


async def test_stop_signal_after_the_click_never_sends_again(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    loop, form = Loop(), Form()

    async def signal():
        while not site.applications:
            await asyncio.sleep(0.05)
        loop.stop.set()
        await asyncio.Event().wait()

    form.on("recognize", signal)

    await _work(form, loop=loop)
    await _work(Form())

    assert len(site.applications) == 1
    assert _state(submission_id) == ("unconfirmed", None, "unconfirmed")


# ── A crash and a restart (ADR-0002) ─────────────────────────────────────────


@pytest.mark.parametrize("step", _BEFORE_CLICK)
async def test_restart_after_a_crash_before_the_click_tries_one_time_more(test_db, site, step):
    submission_id = _queue(test_db, site)
    test_db.close()
    await _crash(submission_id, site, step)
    assert (_rows(submission_id)[0].status, site.applications) == ("running", [])

    await _work(Form())

    assert len(site.applications) == 1
    assert _state(submission_id) == ("confirmed", None, "submitted")
    assert _rows(submission_id)[0].attempt == 2


async def test_second_crash_before_the_click_is_failed(test_db, site):
    submission_id = _queue(test_db, site)
    test_db.close()
    await _crash(submission_id, site, "fill")
    await _crash(submission_id, site, "fill")
    third = Form()

    await _work(third)

    assert third.count("fill") == 0
    assert site.applications == []
    assert _state(submission_id) == ("failed", "technical_failure", "handoff")


@pytest.mark.parametrize("step,applications", [
    ("submit", 0), ("clicked", 1), ("recognize", 1), ("recognized", 1)])
async def test_restart_after_a_crash_with_clicking_is_unconfirmed(test_db, site, step,
                                                                  applications):
    submission_id = _queue(test_db, site)
    test_db.close()
    await _crash(submission_id, site, step, clicked=applications > 0)
    assert _rows(submission_id)[0].status == "clicking"
    again = Form()

    await _work(again)

    assert again.steps == []
    assert len(site.applications) == applications
    assert _state(submission_id) == ("unconfirmed", None, "unconfirmed")
    assert _rows(submission_id)[0].finished_at is not None


async def test_result_and_pause_are_one_save(test_db, site):
    """If the process stops at the save of the pause, there is no result without a pause."""
    submission_id = _queue(test_db, site)
    test_db.close()
    lock, hits = Lock(), []

    def die(conn, cursor, statement, parameters, *args):
        if "apply_worker_state" in statement and "last_submission_finished_at=" in statement:
            hits.append(True)
            lock.held = False
            raise Crash

    event.listen(models.engine, "before_cursor_execute", die)
    try:
        await _work(Form(), lock=lock)
    except Crash:
        pass
    finally:
        event.remove(models.engine, "before_cursor_execute", die)

    assert hits
    assert _state(submission_id)[0] == "clicking"


@pytest.mark.parametrize("new_value,applications,status", [
    ("clicking", 0, "confirmed"), ("confirmed", 1, "unconfirmed")],
    ids=["save-of-clicking", "save-of-the-result"])
async def test_crash_at_a_save_keeps_one_application(test_db, site, new_value, applications,
                                                     status):
    """No `clicking` in the database: no click. No result in the database: `unconfirmed`."""
    submission_id = _queue(test_db, site)
    test_db.close()
    lock, hits = Lock(), []

    def die(conn, cursor, statement, parameters, *args):
        if statement.startswith("UPDATE submissions") and new_value in str(parameters):
            hits.append(True)
            lock.held = False
            raise Crash

    event.listen(models.engine, "before_cursor_execute", die)
    try:
        await _work(Form(), lock=lock)
    except Crash:
        pass
    finally:
        event.remove(models.engine, "before_cursor_execute", die)

    assert hits, f"the worker did not save {new_value}"
    assert len(site.applications) == applications

    await _work(Form())

    assert len(site.applications) == 1
    assert _state(submission_id)[0] == status


async def test_restart_recovers_the_rows_of_all_accounts(test_db, site):
    mine = _queue(test_db, site, status="clicking", attempt=1, clicked_at=NOW)
    with mt.use_account(_other_account(test_db)):
        theirs = _queue(test_db, site, status="running", attempt=2, started_at=NOW)
    test_db.close()
    form = Form()

    await _work(form)

    assert form.steps == []
    assert site.requests == []
    assert _state(mine) == ("unconfirmed", None, "unconfirmed")
    assert _state(theirs) == ("failed", "technical_failure", "handoff")


# ── Three failures turn Unattended Mode off (AC-16) ──────────────────────────

@pytest.mark.parametrize("third", ["failed", "unconfirmed"])
async def test_third_failure_turns_the_mode_off_and_cancels_the_queue(test_db, make_site, third):
    site = make_site(on_post="error_500")
    make_apply_settings(test_db, unattended_enabled_at=NOW - timedelta(hours=3), daily_limit=10)
    _finished(test_db, "failed", 60)
    _finished(test_db, "unconfirmed", 40)
    last = _queue(test_db, site, mode="unattended", approved_at=None)
    waiting = _queue(test_db, site, minutes=1, mode="unattended", approved_at=None)
    approved = _queue(test_db, site, minutes=2)
    test_db.close()
    form = Form()
    if third == "failed":
        form.on("fill", _fail(RuntimeError("boom")))

    await _work(form)

    assert _state(last)[0] == third
    with mt.unscoped(), models.SessionLocal() as db:
        settings = db.query(models.ApplySettings).one()
        assert settings.unattended_enabled_at is None
        assert settings.unattended_off_reason == "three_failures"
    assert _state(waiting) == ("cancelled", "unattended_off", "ready")
    assert _state(approved)[0] == "queued"


async def test_three_failures_before_a_restart_stop_the_next_one(test_db, site):
    """The worker died after the third result, before it turned the mode off."""
    make_apply_settings(test_db, unattended_enabled_at=NOW - timedelta(hours=3), daily_limit=10)
    for minutes in (60, 40, 20):
        _finished(test_db, "failed", minutes)
    submission_id = _queue(test_db, site, mode="unattended", approved_at=None)
    test_db.close()

    await _work(Form())

    assert site.requests == []
    assert _state(submission_id) == ("cancelled", "unattended_off", "ready")


async def test_worker_without_a_vacancy_source_tells_it_one_time(test_db, site, caplog):
    submission_id = _queue(test_db, site)
    test_db.close()
    form = Form()
    form.read_vacancy = None

    await _work(form)

    assert _state(submission_id)[0] == "queued"
    assert len([r for r in caplog.records if "no source of the vacancy" in r.getMessage()]) == 1


# ── Logs ─────────────────────────────────────────────────────────────────────

async def test_log_has_ids_and_codes_only(test_db, make_site, caplog):
    secrets = {"company": "SecretCompany GmbH", "title": "SecretTitle"}
    content = _content({"last_name": "SecretAnswer"})
    site = make_site()
    submission_id = _queue(test_db, site, package=secrets,
                           snapshot={"answers": content["questions"]})
    test_db.close()
    form = Form()
    form.on("fill", _fail(RuntimeError("SecretText of SecretCompany"), times=1))
    caplog.set_level(logging.DEBUG)

    await _work(form)

    assert _state(submission_id)[0] == "confirmed"
    log = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("jobnavigator"))
    assert str(submission_id) in log
    for secret in ("secretcompany", "secrettitle", "secretanswer", "secrettext", "invented-42"):
        assert secret not in log.lower(), secret


# ── The connection of the lock, PostgreSQL ───────────────────────────────────

_HOLDER = text("SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted")


async def test_postgres_clicking_is_committed_on_the_lock_connection(pg_db, site):  # noqa: F811
    submission_id = _queue(pg_db, site)
    pg_db.close()
    engine, form, writers, seen = models.engine, Form(), [], {}

    def spy(conn, cursor, statement, parameters, *args):
        if statement.startswith("UPDATE submissions") and "clicking" in str(parameters):
            writers.append(conn.connection.dbapi_connection.get_backend_pid())

    def look():   # a different connection sees only committed data
        with engine.connect() as conn:
            seen["holder"] = conn.execute(_HOLDER).scalars().all()
            seen["row"] = conn.execute(text(
                "SELECT status, clicked_at IS NOT NULL FROM submissions")).one()

    form.on("submit", look)
    event.listen(engine, "before_cursor_execute", spy)
    try:
        await _work(form, lock=AdvisoryLock(engine))
    finally:
        event.remove(engine, "before_cursor_execute", spy)

    assert tuple(seen["row"]) == ("clicking", True)
    assert writers == seen["holder"] and len(writers) == 1
    assert len(site.applications) == 1
    assert _state(submission_id)[0] == "confirmed"


async def test_postgres_broken_lock_connection_never_clicks(pg_db, site):  # noqa: F811
    submission_id = _queue(pg_db, site)
    pg_db.close()
    engine, form, ended = models.engine, Form(), []

    def cut():
        with engine.begin() as conn:
            ended.extend(conn.execute(text(
                "SELECT pg_terminate_backend(pid, 5000) FROM pg_locks "
                "WHERE locktype = 'advisory' AND granted")).scalars())

    form.on("filled", cut)

    await _work(form, lock=AdvisoryLock(engine))

    assert ended == [True]
    assert site.applications == []
    assert _rows(submission_id)[0].status == "running"
    assert _rows(submission_id)[0].clicked_at is None

    await _work(Form(), lock=AdvisoryLock(engine))

    assert len(site.applications) == 1
    assert _state(submission_id)[0] == "confirmed"
