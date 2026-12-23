"""T28: `answerQuestion` and `confirmFact` of openapi.yaml.

AC-02, AC-05, AC-07, AC-08, AC-09, AC-28, AC-40. A new answer or a confirmed fact changes the
draft, thus the same request makes a new copy and the old hash is not approvable.
The model and the renderer are fakes.
"""
import asyncio
import logging
from datetime import timedelta

import pytest

from backend.apply import repo_settings
from backend.models.db import Submission, VerifiedAnswer, utcnow
from backend.scraper._shared import still_open
from backend.tests import apply_fixtures as fx
from backend.tests.apply_preparation_harness import (
    NEW_GH_URL, SALARY, VACANCY, age_answer, by_id, open_items, question, structure,
)
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    APPS, NOBODY, SUMMARY_FIELDS, browser, client, error, key, ok, owner, person, setup, started,
)
from backend.tests.test_apply_approval import Link, _answer, _fact, _ready as _rows_ready
from backend.tests.test_apply_documents import CONTROL, INVENTED
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)

DETAIL_FIELDS = SUMMARY_FIELDS | {
    "company_id", "resume_id", "cover_letter_id", "application_id", "reason_detail", "form_url",
    "form_source", "form_read_status", "questions", "consents", "facts", "open_items",
    "current_snapshot", "submissions"}
OFFICE = "Which office do you prefer?"
TYPED = "The invented office in Mainz."
PERMIT = "Do you have a work permit for Germany?"
NO_COUNTRY = "Are you authorized to work?"
OTHER_SALARY = "What salary do you expect?"


@pytest.fixture(autouse=True)
def link(monkeypatch):
    fake = Link()
    monkeypatch.setattr(still_open, "check_link", fake)
    return fake


def _prepared(setup, *extra, job=None):
    return asyncio.run(setup.ready(job, form=structure(*extra)))


def _reply_to(c, package_id, question_id, **body):
    return c.post(f"{APPS}/{package_id}/questions/{question_id}/answer", json=body)


def _confirm(c, package_id, fact_id, **body):
    return c.post(f"{APPS}/{package_id}/facts/{fact_id}/confirmation", json=body)


def _approve(c, package_id, sha):
    return c.post(f"{APPS}/{package_id}/approval", json={"snapshot_sha256": sha}, headers=key())


def _state(setup, package_id):
    package = setup.package(package_id)
    stored = sorted((str(a.id), a.value, str(a.confirmed_at))
                    for a in setup.db.query(VerifiedAnswer).all())
    return (package.status, package.answers, package.facts, package.open_items,
            [c.sha256 for c in setup.copies(package_id)], stored)


def _sha(setup, package_id):
    return setup.copies(package_id)[-1].sha256


def _assert_new_copy(c, setup, package_id, old_sha, body):
    """The reply shows the new copy. Only its hash is approvable."""
    copy = setup.copies(package_id)[-1]
    package = setup.package(package_id)
    assert copy.sha256 != old_sha and body["current_snapshot"]["sha256"] == copy.sha256
    assert (copy.answers, copy.facts, copy.consents) == (
        package.answers, package.facts, package.consents)
    repo_settings.set_no_current_employer(setup.db)
    setup.db.commit()
    error(_approve(c, package_id, old_sha), 409, "apply.snapshot_outdated")
    ok(_approve(c, package_id, copy.sha256), 202)


def _new_answer(setup, **values):
    row = repo_settings.create_answer(setup.db, **values)
    setup.db.commit()
    return str(row.id)


def _answers_of(setup, kind):
    setup.db.expire_all()
    return repo_settings.list_answers(setup.db, kind=kind)


def _render_fails(setup):
    async def fail(*args, **kwargs):
        raise RuntimeError("no browser")

    return fail


# ── answerQuestion: a new answer (AC-07, AC-08) ──────────────────────────────

def test_a_new_answer_is_saved_and_makes_a_new_copy(person, setup, started):
    package_id = _prepared(setup, question("q_salary", SALARY))
    old = _sha(setup, package_id)

    body = ok(_reply_to(person, package_id, "q_salary", kind="salary", value="90000"))

    assert set(body) == DETAIL_FIELDS and body["status"] == "ready" and body["open_items"] == []
    (saved,) = _answers_of(setup, "salary")
    assert (saved.value, saved.country) == ("90000", None) and saved.confirmed_at
    assert [p.text for p in repo_settings.list_phrasings(setup.db, saved.id)] == [SALARY]
    shown = by_id(body["questions"])["q_salary"]
    assert (shown["value"], shown["source"], shown["verified_answer_id"]) == (
        "90000", "verified_answer", str(saved.id))
    _assert_new_copy(person, setup, package_id, old, body)


def test_a_saved_answer_is_used_for_the_same_question_again(person, setup, started):
    first = _prepared(setup, question("q_salary", SALARY))
    ok(_reply_to(person, first, "q_salary", kind="salary", value="90000"))

    second = _prepared(setup, question("q_salary", SALARY), job=setup.job(url=NEW_GH_URL))

    assert by_id(setup.package(second).answers)["q_salary"]["value"] == "90000"
    assert setup.package(second).status == "ready"


def test_an_open_answer_becomes_a_verified_answer(person, setup, started):
    package_id = _prepared(setup, question("q_office", OFFICE))

    body = ok(_reply_to(person, package_id, "q_office", kind="other", value=TYPED))

    assert body["status"] == "ready"
    (saved,) = _answers_of(setup, "other")
    assert saved.value == TYPED
    assert by_id(body["questions"])["q_office"]["verified_answer_id"] == str(saved.id)


def test_a_wording_without_a_country_is_not_saved(person, setup, started):
    package_id = _prepared(setup, question("q_permit", NO_COUNTRY, options=("Yes", "No")))

    body = ok(_reply_to(person, package_id, "q_permit", kind="work_permit", country="DE",
                        value="yes"))

    assert by_id(body["questions"])["q_permit"]["value"] == "Yes"
    (saved,) = _answers_of(setup, "work_permit")
    assert saved.country == "DE"
    assert repo_settings.list_phrasings(setup.db, saved.id) == []


def test_a_new_value_cancels_a_queued_submission_that_uses_the_answer(person, setup, started):
    answer_id = _new_answer(setup, kind="salary", value="90000", phrasing=SALARY)
    queued = _prepared(setup, question("q_salary", SALARY))
    submission = asyncio.run(setup.approve(queued, _sha(setup, queued))).id
    other = _prepared(setup, question("q_other", OTHER_SALARY), job=setup.job(url=NEW_GH_URL))

    ok(_reply_to(person, other, "q_other", kind="salary", value="95000"))

    setup.db.expire_all()
    row = setup.db.get(Submission, submission)
    assert (row.status, row.reason_code) == ("cancelled", "answer_removed")
    assert setup.package(queued).status == "needs_input"
    assert [str(a.id) for a in _answers_of(setup, "salary")] == [answer_id]


# ── answerQuestion: confirm an existing answer (AC-07) ───────────────────────

@pytest.mark.parametrize("age, kind", [(1, "answer_to_confirm"), (91, "answer_expired")])
def test_one_confirmation_uses_the_probable_or_old_answer(person, setup, started, age, kind):
    phrasing = SALARY if kind == "answer_expired" else OTHER_SALARY
    answer_id = _new_answer(setup, kind="salary", value="90000", phrasing=phrasing)
    age_answer(setup.db, answer_id=_answers_of(setup, "salary")[0].id, days=age)
    package_id = _prepared(setup, question("q_salary", SALARY))
    assert (kind, "q_salary") in open_items(setup.package(package_id))
    old = _sha(setup, package_id)

    body = ok(_reply_to(person, package_id, "q_salary", verified_answer_id=answer_id))

    assert body["status"] == "ready"
    (saved,) = _answers_of(setup, "salary")
    assert saved.value == "90000"
    assert saved.confirmed_at.replace(tzinfo=None) > (
        utcnow() - timedelta(hours=1)).replace(tzinfo=None)
    assert SALARY in [p.text for p in repo_settings.list_phrasings(setup.db, saved.id)]
    assert by_id(body["questions"])["q_salary"]["verified_answer_id"] == answer_id
    _assert_new_copy(person, setup, package_id, old, body)


# ── answerQuestion: 404, 409, 422 ────────────────────────────────────────────

def test_an_unknown_question_is_not_found(person, setup, started):
    package_id = _prepared(setup)
    before = _state(setup, package_id)

    r = _reply_to(person, package_id, "nothing", kind="other", value=TYPED)

    error(r, 404, "apply.question_not_found")
    assert _state(setup, package_id) == before


def test_an_unknown_answer_is_not_found(person, setup, started, stranger):
    with stranger() as other:
        theirs = str(fx.make_verified_answer(other, kind="salary", country=None).id)
    package_id = _prepared(setup, question("q_salary", SALARY))
    before = _state(setup, package_id)

    for answer_id in (NOBODY, theirs):
        error(_reply_to(person, package_id, "q_salary", verified_answer_id=answer_id), 404,
              "apply.answer_not_found")

    assert _state(setup, package_id) == before


@pytest.mark.parametrize("status", ["preparing", "paused", "approved", "submitted",
                                    "unconfirmed", "handoff", "closed", "withdrawn"])
def test_this_state_takes_no_answer(person, test_db, status):
    ready = _rows_ready(test_db, status=status, answers=[_answer("q1", None, None)])

    r = _reply_to(person, ready.id, "q1", kind="other", value=TYPED)

    error(r, 409, "apply.invalid_state", {"status": status})
    assert test_db.query(VerifiedAnswer).count() == 0


@pytest.mark.parametrize("existing", [False, True], ids=["new", "confirm"])
def test_an_answer_of_another_country_is_refused(person, setup, started, existing):
    answer_id = _new_answer(setup, kind="work_permit", value="yes", country="US")
    package_id = _prepared(setup, question("q_permit", PERMIT, options=("Yes", "No")))
    before = _state(setup, package_id)
    body = ({"verified_answer_id": answer_id} if existing
            else {"kind": "work_permit", "country": "US", "value": "yes"})

    r = _reply_to(person, package_id, "q_permit", **body)

    error(r, 422, "apply.country_mismatch",
          {"question_country": "DE", "answer_country": "US"})
    assert _state(setup, package_id) == before


@pytest.mark.parametrize("body, field", [
    ({"kind": "work_permit", "value": "yes"}, "country"),
    ({"kind": "work_permit", "country": None, "value": "yes"}, "country"),
    ({"kind": "work_permit", "country": "DE", "value": "maybe"}, "value"),
    ({"kind": "work_permit", "country": "Germany", "value": "yes"}, None),
    ({"kind": "nothing", "value": "yes"}, None),
    ({"kind": "work_permit", "country": "DE", "value": ""}, None),
    ({"kind": "work_permit", "country": "DE"}, None),
    ({"verified_answer_id": NOBODY, "value": "yes"}, None),
    ({}, None)])
def test_a_wrong_answer_is_invalid(person, setup, started, body, field):
    package_id = _prepared(setup, question("q_permit", PERMIT, options=("Yes", "No")))
    before = _state(setup, package_id)

    reply = error(_reply_to(person, package_id, "q_permit", **body), 422, "apply.invalid_value")

    assert field is None or reply["details"] == {"field": field}
    assert _state(setup, package_id) == before


def test_the_same_option_in_other_letters_keeps_the_application_ready(person, setup, started):
    """The stored value changes, but the form gets the same option."""
    package_id = _prepared(setup, question("q_office", OFFICE, options=("Berlin", "Mainz")))
    ok(_reply_to(person, package_id, "q_office", kind="other", value="Berlin"))
    *before, _stored = _state(setup, package_id)
    assert before[0] == "ready"

    ok(_reply_to(person, package_id, "q_office", kind="other", value="berlin"))

    package = setup.package(package_id)
    assert (package.status, package.reason_code, package.open_items) == ("ready", None, [])
    assert _state(setup, package_id)[:-1] == tuple(before)
    repo_settings.set_no_current_employer(setup.db)
    setup.db.commit()
    assert ok(_approve(person, package_id, _sha(setup, package_id)), 202)["status"] == "queued"


def test_an_answer_without_a_copy_saves_nothing(person, setup, started, monkeypatch):
    package_id = _prepared(setup, question("q_salary", SALARY))
    before = _state(setup, package_id)
    monkeypatch.setattr("backend.apply.snapshots._render_offline", _render_fails(setup))

    r = _reply_to(person, package_id, "q_salary", kind="salary", value="90000")

    error(r, 503, "apply.copy_failed")
    assert _state(setup, package_id) == before


# ── confirmFact (AC-02) ──────────────────────────────────────────────────────

def _with_invented_fact(setup, job=None):
    setup.model.set_reply(body_paragraphs=[CONTROL, INVENTED])
    package_id = _prepared(setup, job=job)
    fact = next(f for f in setup.package(package_id).facts if f["text"] == INVENTED)
    assert fact["source"] is None
    return package_id, fact["fact_id"]


def _invented(setup, package_id):
    return next(f for f in setup.package(package_id).facts if f["text"] == INVENTED)


def test_a_confirmed_fact_becomes_a_verified_answer(person, setup, started):
    package_id, fact_id = _with_invented_fact(setup)
    old = _sha(setup, package_id)

    body = ok(_confirm(person, package_id, fact_id, text=INVENTED))

    assert set(body) == DETAIL_FIELDS and body["status"] == "ready" and body["open_items"] == []
    (saved,) = _answers_of(setup, "fact")
    assert saved.value == INVENTED and saved.confirmed_at
    fact = _invented(setup, package_id)
    assert (fact["source"], fact["source_ref"]) == ("verified_answer", str(saved.id))
    _assert_new_copy(person, setup, package_id, old, body)


def test_a_confirmed_fact_is_a_source_for_another_application(person, setup, started):
    first, fact_id = _with_invented_fact(setup)
    ok(_confirm(person, first, fact_id, text=INVENTED))

    second = _prepared(setup, job=setup.job(url=NEW_GH_URL))

    assert _invented(setup, second)["source"] == "verified_answer"
    assert setup.package(second).status == "ready"


def test_a_changed_fact_text_is_refused(person, setup, started):
    package_id, fact_id = _with_invented_fact(setup)
    before = _state(setup, package_id)

    r = _confirm(person, package_id, fact_id, text="I led a team of 400 engineers at Google.")

    error(r, 409, "apply.fact_changed")
    assert _state(setup, package_id) == before


def test_an_unknown_fact_is_not_found(person, setup, started):
    package_id, _fact_id = _with_invented_fact(setup)
    before = _state(setup, package_id)

    error(_confirm(person, package_id, "nothing", text=INVENTED), 404, "apply.fact_not_found")
    assert _state(setup, package_id) == before


@pytest.mark.parametrize("status", ["preparing", "paused", "approved", "submitted",
                                    "unconfirmed", "handoff", "closed", "withdrawn"])
def test_this_state_confirms_no_fact(person, test_db, status):
    ready = _rows_ready(test_db, status=status, facts=[_fact("f1", None, None)])

    r = _confirm(person, ready.id, "f1", text="Test fact")

    error(r, 409, "apply.invalid_state", {"status": status})
    assert test_db.query(VerifiedAnswer).count() == 0


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "a\u0000b"},
                                  {"text": "Test fact", "source": "master_cv"}],
                         ids=["absent", "empty", "nul", "extra"])
def test_a_wrong_confirmation_is_invalid(person, test_db, body):
    ready = _rows_ready(test_db, facts=[_fact("f1", None, None)])

    error(_confirm(person, ready.id, "f1", **body), 422, "apply.invalid_value")
    assert test_db.query(VerifiedAnswer).count() == 0


def test_a_confirmation_without_a_copy_saves_nothing(person, setup, started, monkeypatch):
    package_id, fact_id = _with_invented_fact(setup)
    before = _state(setup, package_id)
    monkeypatch.setattr("backend.apply.snapshots._render_offline", _render_fails(setup))

    error(_confirm(person, package_id, fact_id, text=INVENTED), 503, "apply.copy_failed")

    assert _state(setup, package_id) == before


# ── Logs ─────────────────────────────────────────────────────────────────────

def test_the_log_of_the_decisions_has_no_content(person, setup, started, caplog):
    with caplog.at_level(logging.DEBUG, logger="jobnavigator"):
        setup.model.set_reply(body_paragraphs=[CONTROL, INVENTED])
        package_id = _prepared(setup, question("q_office", OFFICE))
        fact_id = _invented(setup, package_id)["fact_id"]
        ok(_confirm(person, package_id, fact_id, text=INVENTED))
        ok(_reply_to(person, package_id, "q_office", kind="other", value=TYPED))
        repo_settings.set_no_current_employer(setup.db)
        setup.db.commit()
        ok(_approve(person, package_id, _sha(setup, package_id)), 202)

    for text in ("Example GmbH", "Backend Developer", TYPED, INVENTED, CONTROL, OFFICE, VACANCY):
        assert text not in caplog.text
