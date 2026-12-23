"""The answer to a question and the confirmation of a fact (AC-02, AC-07, AC-09).

The Verified Answer, the draft and the new copy are one save (draft_edit.save_with_copy).
Do not log questions, answers or facts here.
"""
import logging
import uuid
from dataclasses import dataclass

from backend.apply import answers, draft_edit, repo_settings
from backend.apply.domain.questions import match_option, question_country
from backend.apply.domain.shapes import DOCUMENT_COLUMNS

logger = logging.getLogger("jobnavigator.apply.draft_decisions")

_NO_EDITS = draft_edit.Edits(open_answers={}, consents={}, fact_edits={})


class QuestionNotFound(Exception):
    pass


class AnswerNotFound(Exception):
    pass


class FactNotFound(Exception):
    pass


class FactChanged(Exception):
    """The text that the Job Seeker saw is not the text of the fact."""


class CountryMismatch(Exception):
    def __init__(self, question: str, answer: str):
        super().__init__("The answer is for another country than the question")
        self.details = {"question_country": question, "answer_country": answer}


@dataclass(frozen=True)
class NewAnswer:
    kind: str
    value: str
    country: str | None = None


def _question(package, question_id: str) -> dict:
    """The PDF of the copy answers an upload question, thus it takes no answer."""
    for question in package.answers:
        if question["question_id"] == question_id and question_id not in DOCUMENT_COLUMNS:
            return question
    raise QuestionNotFound


def _check_country(question: dict, country: str | None) -> None:
    asked = question_country(question["text"])
    if asked and country and asked != country:
        raise CountryMismatch(asked, country)


def _save_new(db, question: dict, answer: NewAnswer, new_id):
    _check_country(question, answer.country)
    if question["options"] and match_option(answer.value, question["options"]) is None:
        raise draft_edit.UnknownItem("value")
    if answer.kind in answers._COUNTRY_KINDS and not answer.country:
        raise draft_edit.UnknownItem("country")
    if (answer.kind == "language_level"
            and repo_settings.question_language(question["text"]) is None):
        raise draft_edit.UnknownItem("kind")
    return answers.answer_question(
        db, question, kind=answer.kind, value=answer.value, country=answer.country,
        commit=False, new_id=new_id).answer


def _confirm_existing(db, question: dict, answer_id):
    row = repo_settings.get_answer(db, answer_id)
    if row is None:
        raise AnswerNotFound
    _check_country(question, row.country)
    return answers.confirm_answer(db, question, answer_id, commit=False).answer


def _use(package, question: dict, row) -> None:
    """The question gets the value of the answer and has no open item."""
    value = answers._in_form(row.value, question["options"])
    if value is None:
        raise draft_edit.UnknownItem("value")
    question_id = question["question_id"]
    used = {"value": value, "source": "verified_answer", "verified_answer_id": str(row.id)}
    package.answers = [{**item, **used} if item["question_id"] == question_id else item
                       for item in package.answers]
    package.open_items = [item for item in package.open_items if item["ref_id"] != question_id]


async def answer_question(db, package_id, question_id: str, answer) -> None:
    """`answer`: a `NewAnswer`, or the id of a Verified Answer that the Job Seeker confirms."""
    new_id = uuid.uuid4()   # the two runs of a save must give the same draft

    def change(db, package):
        question = _question(package, question_id)
        row = (_save_new(db, question, answer, new_id) if isinstance(answer, NewAnswer)
               else _confirm_existing(db, question, answer))
        _use(package, _question(package, question_id), row)
        return _NO_EDITS

    await draft_edit.save_with_copy(db, package_id, change)
    logger.info("package %s: question answered", package_id)


async def confirm_fact(db, package_id, fact_id: str, text: str) -> None:
    """The fact becomes a Verified Answer with its exact text."""
    new_id = uuid.uuid4()

    def change(db, package):
        fact = next((f for f in package.facts if f["fact_id"] == fact_id), None)
        if fact is None:
            raise FactNotFound
        if fact["text"] != text:
            raise FactChanged
        answers.confirm_fact(db, text, commit=False, new_id=new_id)
        return _NO_EDITS

    await draft_edit.save_with_copy(db, package_id, change)
    logger.info("package %s: fact confirmed", package_id)
