"""The content of an Application draft from the form and the documents (AC-07, AC-24, AC-40).

The functions read the Verified Answers of this moment and save nothing.
Do not log questions, answers or facts here.
"""
from types import SimpleNamespace

from backend.apply import answers
from backend.apply.domain.consents import is_data_processing_consent
from backend.apply.domain.questions import has_sensitive_topic, question_kind
from backend.apply.domain.shapes import DOCUMENT_COLUMNS
from backend.apply.domain.text import normalize_text

_CONSENT_TO_DECIDE = "The form has a mandatory consent that only you can accept."


def open_questions(db, form: dict) -> list:
    """The questions that the model can draft: open, without an answer and not sensitive."""
    def is_open(question):
        if question["question_id"] in DOCUMENT_COLUMNS:
            return False
        _result, item = answers.resolve_question(db, question)
        return (item is not None and item["kind"] == "answer_missing"
                and question_kind(question["text"]) == "other"
                and not has_sensitive_topic(question["text"]))

    return [question for question in form["questions"] if is_open(question)]


def _answers(db, form: dict, drafts: list) -> tuple[list, list]:
    """(answers, open items). A Verified Answer goes before a draft of the model."""
    drafted = {draft["question_id"]: draft for draft in drafts if draft["value"]}
    found, items = [], []
    for question in form["questions"]:
        result, item = answers.resolve_question(db, question)
        question_id = question["question_id"]
        if question_id in DOCUMENT_COLUMNS:   # the PDF of the copy answers it
            item = None
        elif item and item["kind"] == "answer_missing" and question_id in drafted:
            result, item = drafted[question_id], None
        found.append(result)
        if item and question["required"]:
            items.append(item)
    return found, items


def _facts(db, facts: list, used_answers: list) -> list:
    """The facts with the sources of this moment. A draft that is not used has no facts."""
    values = [" ".join(a["value"].split()) for a in used_answers if a["source"] == "model_draft"]
    kept = [f for f in facts
            if f["document"] != "answer" or any(f["text"] in value for value in values)]
    draft = SimpleNamespace(answers=[], facts=kept, open_items=[], status="preparing")
    answers.ask_again_if_outdated(db, draft)   # an answer can change during the model calls
    return draft.facts


def _consents(form: dict) -> list:
    """Only the mandatory data processing consent is accepted (AC-24)."""
    return [{**consent, "accepted": consent["required"] is True
             and is_data_processing_consent(consent["text"])} for consent in form["consents"]]


def draft_content(db, form: dict | None, documents) -> dict:
    """The draft columns of the package. `form` is None if no form was read."""
    form = form or {"questions": [], "consents": []}
    found, items = _answers(db, form, documents.answers)
    facts = _facts(db, documents.facts, found)
    items += [{"kind": "fact_without_source", "ref_id": fact["fact_id"], "suggested_answer": None}
              for fact in facts if fact["source"] is None]
    return {"answers": found, "consents": _consents(form), "facts": facts, "open_items": items}


def draft_status(open_items: list, consents: list) -> tuple:
    """(status, reason code, detail) of a complete draft. An edit of the draft uses it also.

    A form with a mandatory consent that is not accepted cannot go out (AC-24).
    """
    if any(consent["required"] and not consent["accepted"] for consent in consents):
        return "needs_input", "consent_not_allowed", _CONSENT_TO_DECIDE
    return ("needs_input" if open_items else "ready"), None, None


def form_text(form: dict) -> str:
    """The normalized text of the form, for the copy."""
    asked = [text for q in form["questions"] for text in (q["text"], *q["options"])]
    return normalize_text(" ".join([*asked, *(c["text"] for c in form["consents"])]))
