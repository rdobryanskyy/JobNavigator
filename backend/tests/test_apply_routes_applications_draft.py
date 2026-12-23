"""T27: `updateApplicationDraft`. AC-02, AC-08, AC-22, AC-24. The route needs no PIN.

The model draft of `question_1003` and the texts of the documents come from the fake model.
An edit makes a new copy in the request, thus the old `sha256` is not approvable.
"""
import asyncio
import json
import logging
from types import SimpleNamespace

import pytest

from backend.apply import approval
from backend.models.db import CoverLetter, Resume, VerifiedAnswer
from backend.tests import apply_fixtures as fx
from backend.tests.apply_preparation_harness import (
    SALARY, VISA, by_id, consent, open_items, question, structure,
)
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    APPS, SUMMARY_FIELDS, browser, client, error, ok, owner, person, setup, started,
)
from backend.tests.test_apply_documents import CONTROL, INVENTED, SUMMARY

OFFICE = "Which office do you prefer?"
TYPED = "The invented office in Mainz."
POOL = consent("c_pool", "Keep my data in your talent pool.", False)
TERMS = consent("c_terms", "I accept the terms of the company.", True)


def _ready(setup, *extra, consents=None, **reply):
    if reply:
        setup.model.set_reply(**reply)
    form = structure(*extra, consents=consents)
    return asyncio.run(setup.ready(form=form))


def _patch(c, package_id, **body):
    return c.patch(f"{APPS}/{package_id}", json=body)


def _state(setup, package_id):
    package = setup.package(package_id)
    return (package.status, package.answers, package.consents, package.facts, package.open_items,
            [c.sha256 for c in setup.copies(package_id)])


def _fact(setup, package_id, text, document):
    return next(f for f in setup.package(package_id).facts
                if f["text"] == text and f["document"] == document)


def _documents_text(setup, package_id):
    package = setup.package(package_id)
    cv = setup.db.get(Resume, package.resume_id).json_data
    letter = setup.db.get(CoverLetter, package.cover_letter_id).json_data
    return json.dumps(cv, ensure_ascii=False), json.dumps(letter, ensure_ascii=False)


def _last_copy(setup, package_id):
    """The values of the newest copy. The next version deletes its row (ADR-0003)."""
    copy = setup.copies(package_id)[-1]
    names = ("sha256", "version", "job_text", "form_text", "form_url")
    return SimpleNamespace(**{name: getattr(copy, name) for name in names})


def _assert_new_copy(setup, package_id, old):
    """The old hash is not approvable."""
    new = setup.copies(package_id)[-1]
    assert new.sha256 != old.sha256 and new.version > old.version
    assert (new.job_text, new.form_text, new.form_url) == (
        old.job_text, old.form_text, old.form_url)
    with pytest.raises(approval.ApprovalError) as refused:
        asyncio.run(setup.approve(package_id, old.sha256))
    assert refused.value.code != "apply.invalid_state" or setup.package(
        package_id).status != "ready"
    return new


# ── open_answers (AC-08) ─────────────────────────────────────────────────────

def test_an_edited_draft_is_for_this_application_only(browser, setup, started):
    package_id = _ready(setup)
    old, answers = _last_copy(setup, package_id), setup.db.query(VerifiedAnswer).count()

    r = _patch(browser, package_id, open_answers=[{"question_id": "question_1003", "value": TYPED}])
    body = ok(r)

    assert set(body) == SUMMARY_FIELDS and body["status"] == "ready"
    assert TYPED not in r.text and CONTROL not in r.text
    edited = by_id(setup.package(package_id).answers)["question_1003"]
    assert (edited["value"], edited["source"], edited["verified_answer_id"]) == (
        TYPED, "job_seeker", None)
    assert setup.db.query(VerifiedAnswer).count() == answers
    assert not [f for f in setup.package(package_id).facts
                if f["document"] == "answer" and f["text"] == CONTROL]
    new = _assert_new_copy(setup, package_id, old)
    assert by_id(new.answers)["question_1003"]["value"] == TYPED
    assert asyncio.run(setup.approve(package_id, new.sha256)).status == "queued"


def test_an_answer_to_an_open_question_makes_the_application_ready(browser, setup, started):
    package_id = _ready(setup, question("q_office", OFFICE))
    assert setup.package(package_id).status == "needs_input"

    body = ok(_patch(browser, package_id,
                     open_answers=[{"question_id": "q_office", "value": TYPED}]))

    assert body["status"] == "ready"
    package = setup.package(package_id)
    assert package.open_items == [] and by_id(package.answers)["q_office"]["value"] == TYPED


def test_an_empty_answer_to_a_mandatory_question_asks_again(browser, setup, started):
    package_id = _ready(setup)

    body = ok(_patch(browser, package_id,
                     open_answers=[{"question_id": "question_1003", "value": ""}]))

    assert body["status"] == "needs_input"
    assert ("answer_missing", "question_1003") in open_items(setup.package(package_id))


@pytest.mark.parametrize("question_id", ["q_salary", "question_1001"])
def test_a_sensitive_question_needs_a_verified_answer(browser, setup, started, question_id):
    package_id = _ready(setup, question("q_salary", SALARY))
    before = _state(setup, package_id)

    r = _patch(browser, package_id, open_answers=[
        {"question_id": "question_1003", "value": TYPED},
        {"question_id": question_id, "value": "90000"}])

    error(r, 422, "apply.verified_answer_required", {"question_id": question_id})
    assert _state(setup, package_id) == before


def test_a_value_that_is_no_option_is_refused(browser, setup, started):
    package_id = _ready(setup, question("q_office", OFFICE, options=("Mainz", "Berlin")))
    before = _state(setup, package_id)

    r = _patch(browser, package_id, open_answers=[{"question_id": "q_office", "value": "Rome"}])

    error(r, 422, "apply.invalid_value", {"field": "open_answers"})
    assert _state(setup, package_id) == before


# ── consents (AC-24) ─────────────────────────────────────────────────────────

def test_an_optional_consent_is_accepted_only_by_the_choice(browser, setup, started):
    package_id = _ready(setup, consents=[POOL])
    old = _last_copy(setup, package_id)
    assert setup.package(package_id).consents == [{**POOL, "accepted": False}]

    ok(_patch(browser, package_id, consents=[{"consent_id": "c_pool", "accepted": True}]))

    assert setup.package(package_id).consents == [{**POOL, "accepted": True}]
    new = _assert_new_copy(setup, package_id, old)
    assert new.consents == [{**POOL, "accepted": True}]
    ok(_patch(browser, package_id, consents=[{"consent_id": "c_pool", "accepted": False}]))
    assert setup.package(package_id).consents == [{**POOL, "accepted": False}]


def test_a_mandatory_consent_is_decided_by_the_job_seeker(browser, setup, started):
    package_id = _ready(setup, consents=[TERMS])
    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("needs_input", "consent_not_allowed")

    body = ok(_patch(browser, package_id, consents=[{"consent_id": "c_terms", "accepted": True}]))
    assert (body["status"], body["reason_code"]) == ("ready", None)

    body = ok(_patch(browser, package_id, consents=[{"consent_id": "c_terms", "accepted": False}]))
    assert (body["status"], body["reason_code"]) == ("needs_input", "consent_not_allowed")


# ── fact_edits (AC-02) ───────────────────────────────────────────────────────

def _with_invented_letter(setup):
    package_id = _ready(setup, body_paragraphs=[CONTROL, INVENTED])
    assert setup.package(package_id).status == "needs_input"
    return package_id, _fact(setup, package_id, INVENTED, "cover_letter")


def test_a_removed_fact_leaves_the_letter_and_the_new_copy(browser, setup, started):
    package_id, fact = _with_invented_letter(setup)
    old, master = _last_copy(setup, package_id), dict(setup.master.json_data)

    body = ok(_patch(browser, package_id,
                     fact_edits=[{"fact_id": fact["fact_id"], "new_text": None}]))

    assert body["status"] == "ready"
    assert INVENTED not in [f["text"] for f in setup.package(package_id).facts]
    assert setup.package(package_id).open_items == []
    assert INVENTED not in _documents_text(setup, package_id)[1]
    new = _assert_new_copy(setup, package_id, old)
    assert INVENTED.encode() not in new.cover_letter_pdf and CONTROL.encode() in new.cover_letter_pdf
    assert setup.db.get(Resume, setup.master.id).json_data == master


def test_a_typed_fact_gets_no_source_from_the_typing(browser, setup, started):
    package_id, fact = _with_invented_letter(setup)
    old, answers = _last_copy(setup, package_id), setup.db.query(VerifiedAnswer).count()
    other = "I managed a budget of 9 million euros at Siemens."

    body = ok(_patch(browser, package_id,
                     fact_edits=[{"fact_id": fact["fact_id"], "new_text": other}]))

    assert body["status"] == "needs_input"
    changed = _fact(setup, package_id, other, "cover_letter")
    assert (changed["source"], changed["source_ref"]) == (None, None)
    assert ("fact_without_source", changed["fact_id"]) in open_items(setup.package(package_id))
    letter = _documents_text(setup, package_id)[1]
    assert other in letter and INVENTED not in letter
    assert setup.db.query(VerifiedAnswer).count() == answers
    assert other.encode() in _assert_new_copy(setup, package_id, old).cover_letter_pdf


def test_a_fact_edit_to_a_cv_sentence_has_a_source(browser, setup, started):
    package_id, fact = _with_invented_letter(setup)

    body = ok(_patch(browser, package_id,
                     fact_edits=[{"fact_id": fact["fact_id"], "new_text": SUMMARY}]))

    assert body["status"] == "ready"
    facts = [f for f in setup.package(package_id).facts if f["document"] == "cover_letter"]
    assert facts and all(f["source"] == "master_cv" for f in facts)


def test_a_fact_of_the_tailored_cv_changes_the_cv(browser, setup, started):
    package_id = _ready(setup, summary=INVENTED)
    fact = _fact(setup, package_id, INVENTED, "cv")
    old = _last_copy(setup, package_id)

    ok(_patch(browser, package_id, fact_edits=[{"fact_id": fact["fact_id"], "new_text": None}]))

    assert INVENTED not in _documents_text(setup, package_id)[0]
    assert INVENTED.encode() not in _assert_new_copy(setup, package_id, old).cv_pdf


def test_a_fact_of_a_draft_answer_changes_the_answer(browser, setup, started):
    package_id = _ready(setup, answers=[{"question_id": "question_1003", "answer": INVENTED,
                                         "source_ref": None}])
    fact = _fact(setup, package_id, INVENTED, "answer")

    body = ok(_patch(browser, package_id,
                     fact_edits=[{"fact_id": fact["fact_id"], "new_text": CONTROL}]))

    assert body["status"] == "ready"
    assert by_id(setup.package(package_id).answers)["question_1003"]["value"] == CONTROL


# ── refusals ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("body, field", [
    ({"open_answers": [{"question_id": "nothing", "value": "x"}]}, "open_answers"),
    ({"consents": [{"consent_id": "nothing", "accepted": True}]}, "consents"),
    ({"fact_edits": [{"fact_id": "nothing", "new_text": None}]}, "fact_edits"),
    ({"open_answers": [{"question_id": "question_1003", "value": "x"}],
      "consents": [{"consent_id": "nothing", "accepted": True}]}, "consents"),
    ({}, None),
    ({"status": "ready"}, "status"),
    ({"fact_edits": [{"fact_id": "f"}]}, "fact_edits"),
    ({"open_answers": [{"question_id": "question_1003", "value": "a\u0000b"}]}, "open_answers")])
def test_a_wrong_edit_changes_nothing(browser, setup, started, body, field):
    package_id = _ready(setup)
    before = _state(setup, package_id)

    reply = error(_patch(browser, package_id, **body), 422, "apply.invalid_value")

    assert field is None or reply["details"]["field"] == field
    assert _state(setup, package_id) == before


@pytest.mark.parametrize("status", ["preparing", "paused", "approved", "submitted",
                                    "unconfirmed", "handoff", "closed", "withdrawn"])
def test_an_edit_is_refused_in_this_state(browser, setup, started, status):
    package = fx.make_package(setup.db, setup.job(), status=status,
                              consents=[{**POOL, "accepted": False}])

    r = _patch(browser, package.id, consents=[{"consent_id": "c_pool", "accepted": True}])

    error(r, 409, "apply.invalid_state", {"status": status})
    assert setup.package(package.id).consents == [{**POOL, "accepted": False}]


def test_an_approved_application_keeps_its_approved_content(browser, setup, started):
    package_id = _ready(setup)
    asyncio.run(setup.approve(package_id, setup.copies(package_id)[-1].sha256))
    before = _state(setup, package_id)

    r = _patch(browser, package_id, open_answers=[{"question_id": "question_1003", "value": TYPED}])

    error(r, 409, "apply.invalid_state", {"status": "approved"})
    assert _state(setup, package_id) == before


def test_the_log_has_no_content(browser, setup, started, caplog):
    with caplog.at_level(logging.DEBUG, logger="jobnavigator"):
        package_id = _ready(setup)
        ok(_patch(browser, package_id,
                  open_answers=[{"question_id": "question_1003", "value": TYPED}]))

    for text in ("Example GmbH", "Backend Developer", TYPED, CONTROL, VISA):
        assert text not in caplog.text
