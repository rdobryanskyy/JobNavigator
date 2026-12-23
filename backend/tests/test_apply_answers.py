"""automatic-application T14: find, confirm, change and remove a Verified Answer (Flow 4).

Interface of backend.apply.answers that these tests use:
  resolve_question(db, question: FormQuestion, *, now=None) -> (Question, OpenItem | None)
      The shapes of domain/shapes.py. It does not change the input and saves nothing.
  answer_question(db, question, *, kind, value, country=None) -> AnswerChange
  confirm_answer(db, question, answer_id) -> AnswerChange | None
  confirm_fact(db, text) -> AnswerChange
  change_answer(db, answer_id, value) -> AnswerChange | None
  remove_answer(db, answer_id) -> AnswerChange | None
  AnswerChange has `answer` (a row, None after a removal) and `cancelled_submission_ids`.
  None: the account has no such answer. CountryMismatch: the answer is for another country.
  ValueError: a permit or sponsorship answer has no country.
Each function that writes commits one transaction.

The race test runs only on PostgreSQL (TEST_PG_URL). APPLY_MIGRATIONS_DIR must name the folder of
the staged SQL if it is not in this tree.
"""
import copy
import importlib
import logging
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from backend.accounts import context as mt
from backend.apply import repo, repo_settings
from backend.tests.apply_fixtures import make_job, make_package, make_snapshot
from backend.tests.test_apply_models_settings import PG_URL, pg_schema  # noqa: F401 (fixture)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)

PERMIT_EN = "Do you have a work permit for Germany?"
PERMIT_DE = "Haben Sie eine Arbeitserlaubnis für Deutschland?"
PERMIT_US = "Do you have a work permit for the United States?"
PERMIT_NO_COUNTRY = "Do you have a work permit?"
SPONSOR_EN = "Do you now require visa sponsorship to work in Germany?"
SALARY = "What is your salary expectation?"
SALARY_DE = "Wie ist Ihre Gehaltsvorstellung?"
NOTICE = "What is your notice period?"
START = "What is your earliest start date?"
GERMAN_DE = "Wie gut sind Ihre Deutschkenntnisse?"
GERMAN_EN = "What is your German language level?"
ENGLISH = "What is your English language level?"
OPEN = "Why do you want to work for us?"


def _answers():
    return importlib.import_module("backend.apply.answers")


@pytest.fixture
def db(test_db):
    return test_db


def m_phrasing():
    from backend.models.db import AnswerPhrasing
    return AnswerPhrasing


def _question(text, options=(), question_id="q1", required=True):
    return {"question_id": question_id, "text": text, "required": required,
            "options": list(options)}


def _resolve(db, text, options=(), now=None):
    return _answers().resolve_question(db, _question(text, options), now=now)


def _create(db, kind="work_permit", country="DE", value="yes", phrasing=None):
    """An answer that the Job Seeker added on the answers screen. Returns the id."""
    row = repo_settings.create_answer(db, kind=kind, country=country, value=value,
                                      phrasing=phrasing)
    db.commit()
    return row.id


def _age(db, answer_id, age, now=NOW):
    repo_settings.get_answer(db, answer_id).confirmed_at = now - age
    db.commit()


def _stored(db):
    """Only the committed rows stay."""
    db.rollback()
    db.expire_all()
    return db


def _wordings(db, answer_id):
    return sorted(p.text for p in repo_settings.list_phrasings(db, answer_id))


def _utc(moment):
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _assert_filled(result, answer_id, value):
    question, item = result
    assert item is None
    assert (question["value"], question["source"], question["verified_answer_id"]) == (
        value, "verified_answer", str(answer_id))


def _assert_open(result, *kinds):
    """The question has no answer: no guess, and one open item."""
    question, item = result
    assert (question["value"], question["source"], question["verified_answer_id"]) == (
        None, None, None)
    assert item is not None and item["ref_id"] == question["question_id"]
    assert item["kind"] in kinds, item
    return item


def _assert_to_confirm(result, answer_id):
    item = _assert_open(result, "answer_to_confirm")
    assert item["suggested_answer"]["id"] == str(answer_id)


def _assert_missing(result):
    assert not _assert_open(result, "answer_missing").get("suggested_answer")


# ── Known wording (AC-07) ────────────────────────────────────────────────────

def test_the_same_wording_without_case_and_punctuation_uses_the_answer(db):
    answer_id = _create(db, phrasing=PERMIT_EN)

    result = _resolve(db, "  do you have a WORK permit, for Germany  ", now=NOW)

    _assert_filled(result, answer_id, "yes")
    assert (result[0]["kind"], result[0]["country"]) == ("work_permit", "DE")


def test_resolve_does_not_change_the_form_question(db):
    _create(db, phrasing=PERMIT_EN)
    question = _question(PERMIT_EN, ["Yes", "No"])
    before = copy.deepcopy(question)

    result, _ = _answers().resolve_question(db, question, now=NOW)

    assert question == before
    assert {key: result[key] for key in before} == before


def test_the_value_of_a_choice_question_is_the_option_of_the_form(db):
    answer_id = _create(db, value="yes", phrasing=PERMIT_EN)

    _assert_filled(_resolve(db, PERMIT_EN, ["Yes", "No"], now=NOW), answer_id, "Yes")


@pytest.mark.parametrize("value,options", [
    ("no", ["Yes, from now on", "No, I need a visa"]),
    ("yes", ["Yes, with restrictions", "Yes, without restrictions"]),
    ("3", ["< 3", "3-5", "5+"]),
])
def test_an_answer_that_is_not_equal_to_one_option_is_an_open_item(db, value, options):
    _create(db, value=value, phrasing=PERMIT_EN)

    _assert_open(_resolve(db, PERMIT_EN, options, now=NOW), "answer_missing", "answer_to_confirm")


# ── New wording (AC-07, AC-09) ───────────────────────────────────────────────

def test_a_new_wording_needs_one_confirmation(db):
    answer_id = _create(db, phrasing=PERMIT_EN)

    _assert_to_confirm(_resolve(db, PERMIT_DE, now=NOW), answer_id)
    assert _wordings(_stored(db), answer_id) == [PERMIT_EN]   # a look saves no wording


def test_after_one_confirmation_the_german_and_english_wording_use_one_answer(db):
    answer_id = _create(db, phrasing=PERMIT_EN)

    change = _answers().confirm_answer(db, _question(PERMIT_DE), answer_id)

    assert (change.answer.id, change.cancelled_submission_ids) == (answer_id, [])
    _stored(db)
    for text in (PERMIT_DE, PERMIT_EN):
        _assert_filled(_resolve(db, text, now=NOW), answer_id, "yes")


def test_a_new_answer_is_saved_with_country_date_and_wording(db):
    started = datetime.now(UTC)
    _assert_missing(_resolve(db, PERMIT_EN))

    change = _answers().answer_question(db, _question(PERMIT_EN), kind="work_permit",
                                        country="DE", value="yes")

    answer_id = change.answer.id
    row = repo_settings.get_answer(_stored(db), answer_id)
    assert (row.kind, row.country, row.value) == ("work_permit", "DE", "yes")
    assert _utc(row.confirmed_at) >= started
    assert _wordings(db, answer_id) == [PERMIT_EN]
    _assert_filled(_resolve(db, PERMIT_EN), answer_id, "yes")


def test_a_new_value_for_the_same_kind_and_country_changes_the_one_answer(db):
    answer_id = _create(db, value="70000", kind="salary", country=None, phrasing=SALARY)

    change = _answers().answer_question(db, _question(SALARY_DE), kind="salary", value="75000")

    assert change.answer.id == answer_id
    assert [r.value for r in repo_settings.list_answers(_stored(db))] == ["75000"]
    assert _wordings(db, answer_id) == sorted([SALARY, SALARY_DE])


# ── Another country, no country, unclear country (AC-09, AC-32) ──────────────

@pytest.mark.parametrize("text", [
    PERMIT_US,
    PERMIT_NO_COUNTRY,
    "Do you have a work permit for Germany or Austria?",
    "Are you authorized to work in the EU?",
])
def test_a_german_permit_never_answers_another_or_an_unclear_country(db, text):
    _create(db, phrasing=PERMIT_EN)

    _assert_missing(_resolve(db, text, ["Yes", "No"], now=NOW))


@pytest.mark.parametrize("text", [
    "Do you now require visa sponsorship to work in the United States?",
    "Do you now require visa sponsorship?",
])
def test_a_german_sponsorship_answer_never_answers_another_country(db, text):
    _create(db, kind="visa_sponsorship_now", value="no", phrasing=SPONSOR_EN)

    _assert_missing(_resolve(db, text, now=NOW))


def test_a_saved_wording_without_a_country_does_not_fill_a_permit_question(db):
    """Such a row must not exist. If it does, the answer is still not used."""
    answer_id = _create(db)
    repo_settings.add_phrasing(db, answer_id, PERMIT_NO_COUNTRY)
    db.commit()

    _assert_missing(_resolve(db, PERMIT_NO_COUNTRY, now=NOW))


@pytest.mark.parametrize("kind,text", [
    ("work_permit", PERMIT_NO_COUNTRY),
    ("work_permit", "Do you have a work permit for Germany or Austria?"),
    ("visa_sponsorship_now", "Do you now require visa sponsorship?"),
])
def test_no_wording_is_saved_for_a_permit_question_without_a_clear_country(db, kind, text):
    change = _answers().answer_question(db, _question(text), kind=kind, country="DE", value="yes")

    answer_id = change.answer.id
    row = repo_settings.get_answer(_stored(db), answer_id)
    assert (row.country, row.value) == ("DE", "yes")
    assert _wordings(db, answer_id) == []
    question, item = _resolve(db, text, now=NOW)
    assert question["value"] is None and item is not None


@pytest.mark.parametrize("text", [
    "Will you now or in the future require visa sponsorship?",
    "Will you require sponsorship?",
    "Do you need a work permit?",
    "Do you need a visa?",
    "Are you authorized to work without sponsorship?",
    "Can you legally work here?",
    "Benötigen Sie eine Arbeitserlaubnis?",
    "Brauchen Sie ein Visum?",
    "Haben Sie einen gültigen Aufenthaltstitel?",
    "Do you now or in the future need sponsorship to work in Germany or Austria?",
])
def test_a_permit_topic_without_a_country_is_asked_each_time(db, text):
    """The kind of these questions is "other", but the answer still depends on the country."""
    answers = _answers()
    answers.answer_question(db, _question(text, ["Yes", "No"]), kind="other", value="No")

    _assert_missing(_resolve(_stored(db), text, ["Yes", "No"], now=NOW))
    assert db.query(m_phrasing()).count() == 0


def test_a_usual_open_question_is_saved_and_used_again(db):
    change = _answers().answer_question(db, _question(OPEN), kind="other", value="The team")

    _assert_filled(_resolve(_stored(db), OPEN, now=NOW), change.answer.id, "The team")


def test_one_answer_fills_a_german_and_an_english_choice(db):
    """AC-09: one permit answer for both languages, and no change of its value."""
    answers = _answers()
    answer_id = _create(db, value="yes", phrasing=PERMIT_EN)
    package_id, submission_id = _sent(db, answer_id)
    german = _question(PERMIT_DE, ["Ja", "Nein"])

    _assert_to_confirm(answers.resolve_question(db, german, now=NOW), answer_id)
    change = answers.answer_question(db, german, kind="work_permit", country="DE", value="Ja")

    assert (change.answer.id, change.cancelled_submission_ids) == (answer_id, [])
    _assert_filled(_resolve(_stored(db), PERMIT_DE, ["Ja", "Nein"], now=NOW), answer_id, "Ja")
    _assert_filled(_resolve(db, PERMIT_EN, ["Yes", "No"], now=NOW), answer_id, "Yes")
    assert _status(db, package_id) == "approved"


def test_the_confirmation_for_a_question_without_a_country_saves_no_wording(db):
    answer_id = _create(db)

    _answers().confirm_answer(db, _question(PERMIT_NO_COUNTRY), answer_id)

    assert _wordings(_stored(db), answer_id) == []
    _assert_missing(_resolve(db, PERMIT_NO_COUNTRY, now=NOW))


@pytest.mark.parametrize("kind", ["work_permit", "work_permit_type", "visa_sponsorship_future"])
def test_a_permit_or_sponsorship_answer_must_have_a_country(db, kind):
    answers = _answers()

    with pytest.raises(ValueError):
        answers.answer_question(db, _question(PERMIT_NO_COUNTRY), kind=kind, value="yes")

    assert repo_settings.list_answers(_stored(db)) == []


@pytest.mark.parametrize("call", ["new", "confirm"])
def test_an_answer_of_another_country_is_refused(db, call):
    answers = _answers()
    answer_id = _create(db, country="US")

    with pytest.raises(answers.CountryMismatch):
        if call == "new":
            answers.answer_question(db, _question(PERMIT_EN), kind="work_permit", country="US",
                                    value="no")
        else:
            answers.confirm_answer(db, _question(PERMIT_EN), answer_id)

    assert [(r.country, r.value) for r in repo_settings.list_answers(_stored(db))] == [("US", "yes")]
    assert _wordings(db, answer_id) == []


@pytest.mark.parametrize("country,texts", [
    ("DE", (PERMIT_EN, PERMIT_DE)),
    ("US", (PERMIT_US, "Haben Sie eine Arbeitserlaubnis für die USA?")),
    ("FR", ("Do you have a work permit for France?",
            "Haben Sie eine Arbeitserlaubnis für Frankreich?")),
])
def test_each_country_gets_its_own_answer_in_both_languages(db, country, texts):
    ids = {code: _create(db, country=code, value=f"value {code}") for code in ("DE", "US", "FR")}

    for text in texts:
        _assert_to_confirm(_resolve(db, text, now=NOW), ids[country])


def test_a_new_country_does_not_change_the_answer_of_another_country(db):
    us = _create(db, country="US", value="yes", phrasing=PERMIT_US)

    change = _answers().answer_question(db, _question(PERMIT_EN), kind="work_permit",
                                        country="DE", value="no")

    assert change.answer.id != us
    _stored(db)
    _assert_filled(_resolve(db, PERMIT_US, now=NOW), us, "yes")
    _assert_filled(_resolve(db, PERMIT_EN, now=NOW), change.answer.id, "no")


# ── Language level ───────────────────────────────────────────────────────────

def test_each_language_has_one_level_answer_without_a_country(db):
    answers = _answers()
    german = answers.answer_question(db, _question(GERMAN_DE), kind="language_level",
                                     country="DE", value="B2").answer.id
    _assert_missing(_resolve(db, ENGLISH, now=NOW))

    english = answers.answer_question(db, _question(ENGLISH), kind="language_level",
                                      value="C1").answer.id

    assert english != german
    assert repo_settings.get_answer(_stored(db), german).country is None
    _assert_filled(_resolve(db, GERMAN_DE, now=NOW), german, "B2")
    _assert_to_confirm(_resolve(db, GERMAN_EN, now=NOW), german)


def test_a_level_without_one_clear_language_is_refused(db):
    _create(db, kind="language_level", country=None, value="B2")

    with pytest.raises(ValueError, match="language"):
        _answers().answer_question(db, _question("What is your German and English level?"),
                                   kind="language_level", value="C1")


# ── 90 days (AC-07) ──────────────────────────────────────────────────────────

_DATED = [("salary", SALARY), ("notice_period", NOTICE), ("start_date", START)]


@pytest.mark.parametrize("kind,text", _DATED)
def test_a_dated_answer_is_valid_for_less_than_90_days(db, kind, text):
    answer_id = _create(db, kind=kind, country=None, value="v", phrasing=text)
    _age(db, answer_id, 90 * DAY - MINUTE)

    _assert_filled(_resolve(db, text, now=NOW), answer_id, "v")


@pytest.mark.parametrize("kind,text", _DATED)
def test_a_dated_answer_needs_a_new_confirmation_after_90_days(db, kind, text):
    answer_id = _create(db, kind=kind, country=None, value="v", phrasing=text)
    _age(db, answer_id, 90 * DAY)

    item = _assert_open(_resolve(db, text, now=NOW), "answer_expired")

    assert item["suggested_answer"]["id"] == str(answer_id)


def test_an_old_answer_with_a_new_wording_is_expired_too(db):
    answer_id = _create(db, kind="salary", country=None, value="70000", phrasing=SALARY)
    _age(db, answer_id, 91 * DAY)

    _assert_open(_resolve(db, SALARY_DE, now=NOW), "answer_expired")


def test_the_confirmation_starts_the_90_days_again(db):
    answer_id = _create(db, kind="salary", country=None, value="70000", phrasing=SALARY)
    started = datetime.now(UTC)
    _age(db, answer_id, 91 * DAY, now=started)

    _answers().confirm_answer(db, _question(SALARY), answer_id)

    assert _utc(repo_settings.get_answer(_stored(db), answer_id).confirmed_at) >= started
    _assert_filled(_resolve(db, SALARY), answer_id, "70000")


@pytest.mark.parametrize("value", ["70000", "75000"])
def test_a_change_or_the_same_value_starts_a_new_confirmation_time(db, value):
    answer_id = _create(db, kind="salary", country=None, value="70000", phrasing=SALARY)
    started = datetime.now(UTC)
    _age(db, answer_id, 91 * DAY, now=started)

    change = _answers().change_answer(db, answer_id, value)

    assert change.answer.id == answer_id
    row = repo_settings.get_answer(_stored(db), answer_id)
    assert row.value == value and _utc(row.confirmed_at) >= started


def test_a_permit_answer_does_not_expire(db):
    answer_id = _create(db, phrasing=PERMIT_EN)
    _age(db, answer_id, 400 * DAY)

    _assert_filled(_resolve(db, PERMIT_EN, now=NOW), answer_id, "yes")


# ── Open Answer (AC-08) and a fact without a source (AC-02) ──────────────────

def test_an_open_question_without_an_answer_has_no_guess(db):
    _create(db, kind="other", country=None, value="Because of the team.",
            phrasing="Why did you leave your last employer?")

    _assert_missing(_resolve(db, OPEN, now=NOW))


def test_an_approval_does_not_make_an_open_answer_a_verified_answer(db):
    answers = _answers()
    draft = {**_question(OPEN), "kind": "other", "country": None, "value": "Invented draft.",
             "source": "model_draft", "verified_answer_id": None}
    package = make_package(db, make_job(db), answers=[draft])
    snapshot = make_snapshot(db, package, answers=[draft])

    repo.enqueue_submission(db, package.id, snapshot.id)

    assert repo_settings.list_answers(_stored(db)) == []
    _assert_missing(answers.resolve_question(db, _question(OPEN), now=NOW))


def test_a_separate_save_makes_an_open_answer_a_verified_answer(db):
    change = _answers().answer_question(db, _question(OPEN), kind="other", value="My text.")

    _stored(db)
    _assert_filled(_resolve(db, OPEN, now=NOW), change.answer.id, "My text.")


def test_a_confirmed_fact_is_saved_with_its_exact_text_and_date(db):
    text = "Led a team of 4 developers (2021-2024)."
    started = datetime.now(UTC)

    change = _answers().confirm_fact(db, text)

    (row,) = repo_settings.list_answers(_stored(db))
    assert (row.id, row.kind, row.country, row.value) == (change.answer.id, "fact", None, text)
    assert _utc(row.confirmed_at) >= started


# ── Remove or change an answer (AC-40) ───────────────────────────────────────

def _used_by(answer_id, how):
    """The package content that uses the answer: in an answer or in a fact."""
    answer = {**_question(PERMIT_EN), "kind": "work_permit", "country": "DE", "value": "yes",
              "source": "verified_answer", "verified_answer_id": str(answer_id)}
    fact = {"fact_id": "f1", "text": "yes", "document": "cv", "source": "verified_answer",
            "source_ref": str(answer_id)}
    return {"answers": [answer]} if how == "answers" else {"facts": [fact]}


def _using(db, answer_id, how="answers", status="ready"):
    return make_package(db, make_job(db), status=status, **_used_by(answer_id, how)).id


def _sent(db, answer_id, how="answers", state="queued"):
    """(package id, Submission id) of a Submission in `state` that uses the answer."""
    content = _used_by(answer_id, how)
    package = make_package(db, make_job(db), **content)
    snapshot = make_snapshot(db, package, **content)
    submission = repo.enqueue_submission(db, package.id, snapshot.id)
    ids = package.id, submission.id
    for step in {"queued": (), "running": ("running",), "clicking": ("running", "clicking")}[state]:
        repo.advance_submission(db, ids[1], step)
    return ids


def _remove(db, answer_id, action):
    if action == "remove":
        return _answers().remove_answer(db, answer_id)
    return _answers().change_answer(db, answer_id, "no")


def _status(db, package_id):
    return repo.get_package(db, package_id).status


def _assert_asks_again(db, package_id, how):
    package = repo.get_package(db, package_id)
    assert package.status == "needs_input"
    assert ("q1" if how == "answers" else "f1") in [i["ref_id"] for i in package.open_items]
    if how == "answers":
        assert package.answers[0]["value"] != "yes"
    else:
        assert package.facts[0]["source"] is None


ACTIONS = ["remove", "change"]
PLACES = ["answers", "facts"]


@pytest.mark.parametrize("how", PLACES)
@pytest.mark.parametrize("action", ACTIONS)
def test_a_queued_submission_is_cancelled_and_the_package_asks_again(db, action, how):
    answer_id = _create(db, phrasing=PERMIT_EN)
    package_id, submission_id = _sent(db, answer_id, how)

    change = _remove(db, answer_id, action)

    assert change.cancelled_submission_ids == [submission_id]
    submission = repo.get_submission(_stored(db), submission_id)
    assert (submission.status, submission.reason_code) == ("cancelled", "answer_removed")
    _assert_asks_again(db, package_id, how)


def test_a_removal_deletes_the_answer_and_its_wordings(db):
    answer_id = _create(db, phrasing=PERMIT_EN)

    change = _answers().remove_answer(db, answer_id)

    assert (change.answer, change.cancelled_submission_ids) == (None, [])
    _stored(db)
    assert repo_settings.list_answers(db) == []
    assert repo_settings.find_by_phrasing(db, PERMIT_EN) is None
    _assert_missing(_resolve(db, PERMIT_EN, now=NOW))


@pytest.mark.parametrize("state", ["running", "clicking"])
@pytest.mark.parametrize("action", ACTIONS)
def test_a_submission_that_runs_finishes(db, action, state):
    answer_id = _create(db)
    package_id, submission_id = _sent(db, answer_id, state=state)

    change = _remove(db, answer_id, action)

    assert change.cancelled_submission_ids == []
    assert repo.get_submission(_stored(db), submission_id).status == state
    assert _status(db, package_id) == "approved"
    if state == "running":
        repo.advance_submission(db, submission_id, "clicking")
    repo.advance_submission(db, submission_id, "confirmed")
    assert _status(db, package_id) == "submitted"


@pytest.mark.parametrize("how", PLACES)
@pytest.mark.parametrize("status", ["ready", "preparing", "needs_input"])
@pytest.mark.parametrize("action", ACTIONS)
def test_a_package_without_a_queued_submission_asks_again(db, action, status, how):
    answer_id = _create(db)
    package_id = _using(db, answer_id, how, status)

    change = _remove(db, answer_id, action)

    assert change.cancelled_submission_ids == []
    _assert_asks_again(_stored(db), package_id, how)


@pytest.mark.parametrize("status", ["submitted", "handoff", "closed", "withdrawn"])
def test_a_package_that_cannot_ask_again_keeps_its_state(db, status):
    answer_id = _create(db)
    package_id = _using(db, answer_id, status=status)

    _answers().remove_answer(db, answer_id)

    assert repo_settings.list_answers(_stored(db)) == []
    assert _status(db, package_id) == status


def _suggests(db, answer_id, options=()):
    """A package that asks to confirm the answer. Its draft does not use the answer yet."""
    question, item = _answers().resolve_question(db, _question(SALARY, options), now=NOW)
    assert item["suggested_answer"]["value"] == "70000"
    return make_package(db, make_job(db), status="needs_input", answers=[question],
                        open_items=[item, {"kind": "consent_missing", "ref_id": "c1"}]).id


def test_a_change_updates_the_suggested_answer(db):
    answer_id = _create(db, kind="salary", country=None, value="70000")
    package_id = _suggests(db, answer_id)

    _answers().change_answer(db, answer_id, "75000")

    package = repo.get_package(_stored(db), package_id)
    item, other = package.open_items
    assert (item["kind"], item["ref_id"]) == ("answer_to_confirm", "q1")
    assert item["suggested_answer"]["value"] == "75000"
    assert other == {"kind": "consent_missing", "ref_id": "c1"}
    assert package.status == "needs_input"


@pytest.mark.parametrize("action,options", [("remove", ()), ("change", ("70000", "80000"))])
def test_a_suggested_answer_that_is_no_longer_possible_goes_away(db, action, options):
    answer_id = _create(db, kind="salary", country=None, value="70000")
    package_id = _suggests(db, answer_id, options)

    _remove(db, answer_id, action)

    package = repo.get_package(_stored(db), package_id)
    assert package.open_items[0] == {
        "kind": "answer_missing", "ref_id": "q1", "suggested_answer": None}
    assert len(package.open_items) == 2


def test_packages_of_another_answer_are_not_changed(db):
    answer_id = _create(db)
    other = _create(db, country="US")
    ready = _using(db, other)
    queued, submission_id = _sent(db, other)

    change = _answers().remove_answer(db, answer_id)

    assert change.cancelled_submission_ids == []
    _stored(db)
    assert (_status(db, ready), _status(db, queued)) == ("ready", "approved")
    assert repo.get_submission(db, submission_id).status == "queued"


def test_the_same_value_again_cancels_nothing(db):
    answer_id = _create(db)
    package_id, submission_id = _sent(db, answer_id)

    change = _answers().change_answer(db, answer_id, "yes")

    assert change.cancelled_submission_ids == []
    assert repo.get_submission(_stored(db), submission_id).status == "queued"
    assert _status(db, package_id) == "approved"


def test_a_new_answer_to_a_question_cancels_the_queue_of_the_old_value(db):
    answer_id = _create(db)
    package_id, submission_id = _sent(db, answer_id)

    change = _answers().answer_question(db, _question(PERMIT_DE), kind="work_permit",
                                        country="DE", value="no")

    assert change.cancelled_submission_ids == [submission_id]
    assert _status(_stored(db), package_id) == "needs_input"


@pytest.mark.parametrize("action", ACTIONS)
def test_a_removal_or_change_is_one_commit(db, action):
    answer_id = _create(db)
    _sent(db, answer_id)
    _using(db, answer_id)
    commits = []

    def count(conn):
        commits.append(1)

    event.listen(db.get_bind(), "commit", count)
    try:
        _remove(db, answer_id, action)
    finally:
        event.remove(db.get_bind(), "commit", count)

    assert len(commits) == 1


@pytest.mark.parametrize("failing", ["UPDATE application_packages", "UPDATE submissions"])
@pytest.mark.parametrize("action", ACTIONS)
def test_a_failure_during_a_removal_or_change_saves_nothing(db, action, failing):
    _answers()
    answer_id = _create(db)
    queued, submission_id = _sent(db, answer_id)
    ready = _using(db, answer_id)

    def crash(conn, cursor, statement, *args):
        if statement.startswith(failing):
            raise RuntimeError("injected crash")

    event.listen(db.get_bind(), "before_cursor_execute", crash)
    try:
        with pytest.raises(Exception, match="injected crash"):
            _remove(db, answer_id, action)
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", crash)

    _stored(db)
    assert repo_settings.get_answer(db, answer_id).value == "yes"
    assert repo.get_submission(db, submission_id).status == "queued"
    assert (_status(db, queued), _status(db, ready)) == ("approved", "ready")


# ── Another account, logs ────────────────────────────────────────────────────

def test_the_answers_of_another_account_look_absent(db):
    from backend.models.db import Account
    answers = _answers()
    answer_id = _create(db, phrasing=PERMIT_EN)
    package_id, submission_id = _sent(db, answer_id)
    other = Account(name="Partner", role="member")
    db.add(other)
    db.commit()

    with mt.use_account(other.id, session=db):
        _assert_missing(answers.resolve_question(db, _question(PERMIT_EN), now=NOW))
        _assert_missing(answers.resolve_question(db, _question(PERMIT_DE), now=NOW))
        assert answers.confirm_answer(db, _question(PERMIT_DE), answer_id) is None
        assert answers.change_answer(db, answer_id, "no") is None
        assert answers.remove_answer(db, answer_id) is None
        db.rollback()

    _stored(db)
    assert repo_settings.get_answer(db, answer_id).value == "yes"
    assert _wordings(db, answer_id) == [PERMIT_EN]
    assert repo.get_submission(db, submission_id).status == "queued"
    assert _status(db, package_id) == "approved"


def test_no_answer_text_goes_to_the_log(db, caplog):
    answers = _answers()
    secret, newer = "Zx-secret-91500", "Zx-newer-99000"
    caplog.set_level(logging.DEBUG, logger="jobnavigator")

    answer_id = answers.answer_question(db, _question(SALARY), kind="salary",
                                        value=secret).answer.id
    answers.resolve_question(db, _question(SALARY))
    answers.change_answer(db, answer_id, newer)
    answers.confirm_fact(db, secret)
    answers.remove_answer(db, answer_id)

    assert secret not in caplog.text and newer not in caplog.text


# ── Race: an Approval during a removal (PostgreSQL) ──────────────────────────

@pytest.mark.parametrize("action", ACTIONS)
def test_pg_an_approval_during_a_removal_leaves_no_queued_submission(pg_schema, action):  # noqa: F811
    """The removal stops before its first write. Then another session tries to approve."""
    from backend.models import db as m
    _answers()
    engine = pg_schema("jn_answers")
    m.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with mt.unscoped(), factory() as session:
        owner = m.Account(name="Owner", role="owner", color=m.ACCOUNT_COLORS[0])
        session.add(owner)
        session.commit()
        owner_id = owner.id
    mt.remember_owner(engine, owner_id)

    with mt.use_account(owner_id), factory() as session:
        answer_id = _create(session)
        content = _used_by(answer_id, "answers")
        package = make_package(session, make_job(session, id=uuid.uuid4()), **content)
        package_id = package.id
        snapshot_id = make_snapshot(session, package, **content).id

    paused, approved = threading.Event(), threading.Event()
    local = threading.local()
    errors = []

    def pause(conn, cursor, statement, *args):
        if getattr(local, "remover", False) and statement.startswith(("UPDATE ", "DELETE ")):
            local.remover = False
            paused.set()
            approved.wait(timeout=2)   # a removal that holds a lock makes the Approval wait

    def remover():
        local.remover = True
        try:
            with mt.use_account(owner_id), factory() as session:
                _remove(session, answer_id, action)
        except Exception as error:  # noqa: BLE001 - the test thread reports it
            errors.append(error)
        finally:
            paused.set()

    event.listen(engine, "before_cursor_execute", pause)
    try:
        thread = threading.Thread(target=remover, daemon=True)
        thread.start()
        assert paused.wait(timeout=10)
        try:
            with mt.use_account(owner_id), factory() as session:
                repo.enqueue_submission(session, package_id, snapshot_id)
        except repo.InvalidState:
            pass   # the package asks for the answer again
        finally:
            approved.set()
        thread.join(timeout=20)
    finally:
        event.remove(engine, "before_cursor_execute", pause)

    assert not thread.is_alive() and not errors, errors
    with mt.use_account(owner_id), factory() as session:
        assert session.query(m.Submission).filter(m.Submission.status == "queued").count() == 0
        assert repo.get_package(session, package_id).status == "needs_input"
