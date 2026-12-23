"""The edit of an Application draft by the Job Seeker (AC-02, AC-08, AC-24).

A fact edit changes the text also in the Tailored CV, the Cover Letter or the answer where it
stands. After each edit, code makes all facts again from the full texts. The text that the Job
Seeker types as an open answer is the answer itself, thus it has no new facts. The edit and its
new copy are one save, so the old copy is not approvable and an error saves nothing.
A decision about an answer or a fact (draft_decisions.py) saves its copy in the same way.
Do not log questions, answers or facts here.
"""
import logging
from dataclasses import dataclass
from types import SimpleNamespace

from sqlalchemy.exc import IntegrityError

from backend.apply import (
    answers as verified, documents, fact_places, repo, repo_settings, snapshots,
)
from backend.apply.domain.questions import has_sensitive_topic, match_option, question_kind
from backend.apply.domain.shapes import DOCUMENT_COLUMNS
from backend.apply.preparation_draft import draft_status
from backend.models.db import ApplicationPackage, CoverLetter, PackageSnapshot, Resume

logger = logging.getLogger("jobnavigator.apply.draft_edit")

_EDITABLE = ("needs_input", "ready")
# An edit can remove the cause of these reasons. The other reasons are not about the draft.
_DRAFT_REASONS = ("consent_not_allowed", "answer_removed", "answer_not_verified")
_SAVE_ATTEMPTS = 3


class NotEditable(Exception):
    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


class UnknownItem(ValueError):
    """An item or a value that the draft does not take."""

    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


class VerifiedAnswerRequired(ValueError):
    def __init__(self, question_id: str):
        super().__init__(question_id)
        self.question_id = question_id


class CopyFailed(Exception):
    """The PDF files could not be made. Nothing is saved."""


@dataclass(frozen=True)
class Edits:
    open_answers: dict   # question_id -> text
    consents: dict       # consent_id -> bool
    fact_edits: dict     # fact_id -> new text, or None for a removal


# ── Open answers and consents ────────────────────────────────────────────────

def _typed_answer(question: dict, value: str) -> dict:
    """The question with the text of the Job Seeker."""
    if question_kind(question["text"]) != "other" or has_sensitive_topic(question["text"]):
        raise VerifiedAnswerRequired(question["question_id"])
    return _with_value(question, value.strip(), "open_answers")


def _with_value(question: dict, value: str, field: str) -> dict:
    if value and question["options"]:
        value = match_option(value, question["options"])
        if value is None:
            raise UnknownItem(field)
    if (value or None) == question["value"]:
        return question
    return {**question, "value": value or None, "source": "job_seeker" if value else None,
            "verified_answer_id": None}


def _edit_answers(answers: list, values: dict) -> list:
    known = {a["question_id"] for a in answers if a["question_id"] not in DOCUMENT_COLUMNS}
    if not values.keys() <= known:
        raise UnknownItem("open_answers")
    return [_typed_answer(a, values[a["question_id"]]) if a["question_id"] in values else a
            for a in answers]


def _edit_consents(consents: list, choices: dict) -> list:
    if not choices.keys() <= {c["consent_id"] for c in consents}:
        raise UnknownItem("consents")
    return [{**c, "accepted": choices.get(c["consent_id"], c["accepted"])} for c in consents]


# ── Facts ────────────────────────────────────────────────────────────────────

def _fact_texts(package, places: dict, answers: list, edits: dict) -> dict:
    """{(document, path): text} of the places that `edits` changes."""
    same_answers = {a["question_id"] for a, old in zip(answers, package.answers) if a is old}
    changes = []
    for fact_id, new in edits.items():
        place = places.get(fact_id)
        # Without a place, the text was changed elsewhere or in this request
        if place is None or (place[0].document == "answer"
                             and place[0].path[1] not in same_answers):
            raise UnknownItem("fact_edits")
        changes.append((place, " ".join((new or "").split())))
    return fact_places.new_texts(changes)


def _stated(package, places: dict, fact_edits: dict, long_sources: frozenset) -> dict:
    """{question_id: texts} of the claims in the answers: the old facts and the new texts."""
    stated = {}
    for fact in package.facts:
        if fact["document"] == "answer" and fact["fact_id"] in places:
            new = fact_edits.get(fact["fact_id"]) or ""
            stated.setdefault(places[fact["fact_id"]][0].path[1], set()).update(
                [fact["text"], *documents._parts(new, long_sources)])
    return stated


def _without_ids(facts: list) -> list:
    return [{**fact, "fact_id": None} for fact in facts]


def _open_items(items: list, before: list, answers: list, facts: list) -> list:
    """The open items after the edit of the answers and the new check of the facts."""
    changed = [a for a, old in zip(answers, before) if a != old]
    ids = {a["question_id"] for a in changed}
    kept = [i for i in items if i["ref_id"] not in ids and i["kind"] != "fact_without_source"]
    missing = [("answer_missing", a["question_id"]) for a in changed
               if a["required"] and not a["value"]]
    missing += [("fact_without_source", f["fact_id"]) for f in facts if f["source"] is None]
    return kept + [{"kind": kind, "ref_id": ref_id, "suggested_answer": None}
                   for kind, ref_id in missing]


# ── One edit ─────────────────────────────────────────────────────────────────

def _documents_of(db, package) -> tuple:
    """(Tailored CV row, Cover Letter row). The Master CV is never changed."""
    resume = db.query(Resume).filter(
        Resume.id == package.resume_id, Resume.is_base.isnot(True)).populate_existing().first()
    letter = db.query(CoverLetter).filter(
        CoverLetter.id == package.cover_letter_id).populate_existing().first()
    return resume, letter


def _result(db, package, resume, letter, edits: Edits) -> dict:
    """The values of the package and the documents after the edit."""
    cv_data = resume.json_data if resume else None
    letter_data = letter.json_data if letter else None
    answers = _edit_answers(package.answers, edits.open_answers)
    consents = _edit_consents(package.consents, edits.consents)
    master = fact_places.current_master(db)
    confirmed = repo_settings.list_answers(db, kind="fact")
    long_sources = documents._long_sources(master, confirmed)
    places = fact_places.find_places(
        package.facts, fact_places.slots_of(cv_data, letter_data, package.answers, master),
        long_sources)
    texts = _fact_texts(package, places, answers, edits.fact_edits)
    new_cv = fact_places.changed_cv(cv_data, texts) if resume else None
    new_letter = fact_places.changed_letter(letter_data, texts) if letter else None
    if new_letter != letter_data and not new_letter["body_paragraphs"]:
        raise UnknownItem("fact_edits")   # an Application must not have an empty Cover Letter
    typed = {path[1]: text for (document, path), text in texts.items() if document == "answer"}
    answers = [_with_value(a, typed[a["question_id"]], "fact_edits")
               if a["question_id"] in typed else a for a in answers]
    stated = _stated(package, places, edits.fact_edits, long_sources)
    return _checked(db, package, answers, consents, new_cv, new_letter,
                    lambda checked: fact_places.facts_of(
                        new_cv, new_letter, checked, master, confirmed, stated))


def _checked(db, package, answers, consents, cv, letter, make_facts) -> dict:
    """The values with all answers and sources checked again."""
    draft = SimpleNamespace(answers=answers, facts=[], open_items=package.open_items,
                            status="preparing")
    verified.ask_again_if_outdated(db, draft)
    facts = make_facts(draft.answers)
    items = _open_items(draft.open_items, package.answers, draft.answers, facts)
    status, code, detail = draft_status(items, consents)
    if code is None and package.reason_code not in _DRAFT_REASONS:
        code, detail = package.reason_code, package.reason_detail
    return {"answers": draft.answers, "consents": consents, "facts": facts, "open_items": items,
            "status": status, "reason_code": code, "reason_detail": detail,
            "cv": cv, "letter": letter}


def _draft(answers, consents, facts, cv, letter) -> tuple:
    """What a copy shows. A change of this gives a new copy."""
    return answers, consents, _without_ids(facts), cv, letter


def _start_transaction(db, package_id) -> None:
    """A write that changes nothing. Without it, SQLite commits a savepoint of `change`."""
    db.query(ApplicationPackage).filter(ApplicationPackage.id == package_id).update(
        {ApplicationPackage.updated_at: ApplicationPackage.updated_at}, synchronize_session=False)


def _keep_draft(package, facts: list, result: dict) -> None:
    """The same draft with its fact ids, as the copy has it. Its state can be a new one.

    A decision can change the stored answer only, for example "yes" to "Yes".
    """
    ids = {fact["fact_id"] for fact in facts}
    lost = [item for item in package.open_items if item["ref_id"] in ids]
    others = [item for item in result["open_items"] if item["kind"] != "fact_without_source"]
    package.answers, package.consents, package.facts = result["answers"], result["consents"], facts
    package.open_items = others + lost
    package.status = result["status"]
    repo._set_reason(package, result["reason_code"], result["reason_detail"])


def _apply(db, package_id, change) -> tuple:
    """(package, new values or None) with the change in the open transaction.

    `change(db, package)` saves a decision, if there is one, and gives the `Edits`.
    """
    repo_settings._lock_account(db)   # as for an Approval: it cannot take the package now
    package = repo._require(db, ApplicationPackage, package_id, lock=True)
    if package.status not in _EDITABLE:
        raise NotEditable(package.status)
    _start_transaction(db, package_id)
    resume, letter = _documents_of(db, package)
    facts = package.facts
    before = _draft(package.answers, package.consents, facts,
                    resume.json_data if resume else None, letter.json_data if letter else None)
    result = _result(db, package, resume, letter, change(db, package))
    if before == _draft(*(result[name] for name in ("answers", "consents", "facts", "cv",
                                                     "letter"))):
        _keep_draft(package, facts, result)
        return package, None
    for name in ("answers", "consents", "facts", "open_items", "status"):
        setattr(package, name, result[name])
    repo._set_reason(package, result["reason_code"], result["reason_detail"])
    if resume:
        resume.json_data = result["cv"]
    if letter:
        letter.json_data = result["letter"]
    db.flush()
    return package, result


# ── Save with the new copy ───────────────────────────────────────────────────

def _comparable(result: dict | None) -> dict | None:
    """Without the suggested answers: their times differ between two runs of a decision."""
    if result is None:
        return None
    items = [(item["kind"], item["ref_id"]) for item in result["open_items"]]
    return {**result, "open_items": items}


def _try(db, package_id, change) -> tuple | None:
    """(values, fields of the copy, its pages). Only a change without a copy is saved."""
    package, result = _apply(db, package_id, change)
    last = (db.query(PackageSnapshot.job_text, PackageSnapshot.form_text)
            .filter(PackageSnapshot.package_id == package_id)
            .order_by(PackageSnapshot.version.desc()).first())
    if result is None or last is None:
        db.commit()
        return None
    inputs = snapshots._inputs(package)
    pages = snapshots._pages(db, inputs)
    db.rollback()   # no open transaction during the render, and nothing is saved before it
    return result, inputs, pages, {"job_text": last.job_text, "form_text": last.form_text}


def _save(db, package_id, change, expected: dict, inputs: dict, content: dict) -> None:
    """The change and its copy in one transaction, if nothing changed during the render."""
    for attempt in range(_SAVE_ATTEMPTS):
        try:
            package, result = _apply(db, package_id, change)
        except UnknownItem:
            result = None
        if _comparable(result) != _comparable(expected):
            db.rollback()
            package = repo._require(db, ApplicationPackage, package_id)
            raise NotEditable(package.status)
        try:
            snapshots._save_copy(db, package_id, inputs, content)
            return
        except IntegrityError:   # SQLite has no row lock: another caller took the version
            db.rollback()
            if attempt == _SAVE_ATTEMPTS - 1:
                raise


async def save_with_copy(db, package_id, change) -> None:
    """Save the change (see `_apply`) and its new copy together. An error saves nothing.

    repo.NotFound, repo.InvalidState, NotEditable, CopyFailed, and the errors of `change`.
    """
    try:
        prepared = _try(db, package_id, change)
        if prepared is None:
            return
        expected, inputs, pages, texts = prepared
        try:
            pdfs = await snapshots._render_pages(pages)
        except Exception as error:   # no browser, for example
            logger.warning("package %s: no copy, %s", package_id, type(error).__name__)
            raise CopyFailed from error
        _save(db, package_id, change, expected, inputs, snapshots._content(inputs, pdfs, **texts))
    except Exception:
        db.rollback()
        raise


async def update_draft(db, package_id, edits: Edits) -> None:
    """The edit of the draft. Also UnknownItem and VerifiedAnswerRequired."""
    await save_with_copy(db, package_id, lambda _db, _package: edits)
    logger.info("package %s: draft edited", package_id)
