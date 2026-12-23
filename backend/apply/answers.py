"""Find, confirm, change and remove a Verified Answer (SAD §6 Flow 4).

`resolve_question` saves nothing. Each other function commits one transaction.
With `commit=False` the caller commits, and `new_id` is the id of an answer that the call makes.
None: the account has no such answer. Do not log answers here.
"""
from contextlib import contextmanager
from dataclasses import dataclass

from backend.apply import repo, repo_settings
from backend.apply.domain.questions import (
    has_permit_topic, match_option, question_country, question_kind, yes_or_no,
)
from backend.apply.domain.shapes import FormQuestion, OpenItem, Question
from backend.apply.domain.text import normalize_text, text_hash
from backend.apply.domain.timing import _utc, answer_expired, answer_expires_at
from backend.apply.facts import check_facts
from backend.models.db import (
    AnswerPhrasing, ApplicationPackage, PackageSnapshot, Submission, VerifiedAnswer, utcnow,
)

# An answer of these kinds is valid for one country only (AC-09)
_COUNTRY_KINDS = frozenset({
    "work_permit", "work_permit_type", "visa_sponsorship_now", "visa_sponsorship_future"})
# A package in these states asks again. `approved` only if its queued Submission is cancelled.
_OPEN_STATUSES = ("preparing", "needs_input", "ready")
_REMOVED = "answer_removed"


class CountryMismatch(Exception):
    """The answer is for another country than the question."""


@dataclass(frozen=True)
class AnswerChange:
    answer: VerifiedAnswer | None   # None after a removal
    cancelled_submission_ids: list


def _in_form(value: str, options) -> str | None:
    """The stored value as a question takes it: with options, the equal option or None."""
    return match_option(value, options) if options else value


# ── Find an answer ───────────────────────────────────────────────────────────

def _fits(text: str, answer) -> bool:
    """True if this wording can lead to `answer`. No clear country: no permit wording (AC-09)."""
    country = question_country(text)
    by_country = question_kind(text) in _COUNTRY_KINDS or answer.kind in _COUNTRY_KINDS
    if country is None and (by_country or has_permit_topic(text)):
        return False
    if by_country:
        return answer.country == country
    return country is None or answer.country in (None, country)


def _one_answer(db, kind, country, text):
    """The one answer of this kind and country, for a level also of this language."""
    if kind in _COUNTRY_KINDS and country is None:
        return None
    if kind == "language_level" and repo_settings.question_language(text) is None:
        return None
    return repo_settings._same_answer(db, kind, country, text)


def _probable_answer(db, kind, country, text):
    """The answer to confirm for a new wording (AC-07), or None."""
    found = _one_answer(db, kind, country, text)
    if found is None and country is not None and kind not in _COUNTRY_KINDS:
        found = _one_answer(db, kind, None, text)
    return found


def _view(db, answer) -> dict:
    """`VerifiedAnswer` of openapi.yaml, as JSON values."""
    def iso(moment):
        return _utc(moment).isoformat() if moment else None

    return {
        "id": str(answer.id), "kind": answer.kind, "country": answer.country,
        "value": answer.value, "origin": answer.origin,
        "confirmed_at": iso(answer.confirmed_at),
        "expires_at": iso(answer_expires_at(answer.kind, answer.confirmed_at)),
        "phrasings": [{"id": str(p.id), "text": p.text, "lang": p.lang}
                      for p in repo_settings.list_phrasings(db, answer.id)],
        "created_at": iso(answer.created_at), "updated_at": iso(answer.updated_at),
    }


def _open_item(kind, ref_id, suggested=None) -> OpenItem:
    return {"kind": kind, "ref_id": ref_id, "suggested_answer": suggested}


def resolve_question(db, question: FormQuestion, *,
                     now=None) -> tuple[Question, OpenItem | None]:
    """The question with its answer, or with an open item. Never a guess."""
    text = question["text"]
    kind, country = question_kind(text), question_country(text)
    result = {**question, "options": list(question["options"]), "kind": kind, "country": country,
              "value": None, "source": None, "verified_answer_id": None}

    known = repo_settings.find_by_phrasing(db, text)
    if known is not None and not _fits(text, known):
        known = None
    answer = known or _probable_answer(db, kind, country, text)
    value = None
    if answer is not None:
        value = _in_form(answer.value, question["options"])

    if value is None:
        item = _open_item("answer_missing", question["question_id"])
    elif answer_expired(answer.kind, answer.confirmed_at, now or utcnow()):
        item = _open_item("answer_expired", question["question_id"], _view(db, answer))
    elif known is None:
        item = _open_item("answer_to_confirm", question["question_id"], _view(db, answer))
    else:
        return {**result, "value": value, "source": "verified_answer",
                "verified_answer_id": str(answer.id)}, None
    return result, item


# ── Packages that use an answer (AC-40) ──────────────────────────────────────

def _suggests(open_items, answer_id: str) -> bool:
    return any((item.get("suggested_answer") or {}).get("id") == answer_id
               for item in open_items or ())


def _uses(answers, facts, answer_id: str) -> bool:
    return (any(a.get("verified_answer_id") == answer_id for a in answers or ())
            or any(f.get("source_ref") == answer_id for f in facts or ()))


def _lock_queue(db) -> list:
    """The queued Submissions with the content of their copies, locked."""
    return (db.query(Submission.id, Submission.package_id,
                     PackageSnapshot.answers, PackageSnapshot.facts)
            .join(PackageSnapshot, PackageSnapshot.id == Submission.snapshot_id)
            .filter(Submission.status == "queued")
            .order_by(Submission.id)
            .with_for_update(of=Submission, key_share=True).all())


def _lock_users(db, answer_id) -> tuple[list, list]:
    """(packages with the answer in their draft, queued Submissions to cancel), all locked.

    The package lock stops an Approval until the end of the transaction.
    """
    ref = str(answer_id)
    # Submissions before packages: the same order of the locks as for a Submission result
    queued_users = {row.package_id for row in _lock_queue(db) if _uses(row.answers, row.facts, ref)}
    rows = db.query(ApplicationPackage.id, ApplicationPackage.answers, ApplicationPackage.facts,
                    ApplicationPackage.open_items).filter(
        ApplicationPackage.status.in_((*_OPEN_STATUSES, "approved"))).all()
    ids = queued_users | {row.id for row in rows if _uses(row.answers, row.facts, ref)
                          or _suggests(row.open_items, ref)}
    packages = (db.query(ApplicationPackage).filter(ApplicationPackage.id.in_(ids))
                .order_by(ApplicationPackage.id)
                .with_for_update(key_share=True).populate_existing().all())
    # Read the queue again: an Approval can end while this call waits for a package
    cancel = [row for row in _lock_queue(db)
              if row.package_id in ids
              and (row.package_id in queued_users or _uses(row.answers, row.facts, ref))]
    cancelled_packages = {row.package_id for row in cancel}
    affected = [p for p in packages
                if p.status in _OPEN_STATUSES or p.id in cancelled_packages]
    return affected, [row.id for row in cancel]


def _new_suggestions(package, ref: str, view: dict | None) -> list:
    """The open items with the new value of the answer, or without it if it is not possible."""
    options = {a["question_id"]: a.get("options") or [] for a in package.answers}

    def renew(item):
        if not _suggests([item], ref):
            return item
        choices = options.get(item["ref_id"])
        if view is None or (choices and match_option(view["value"], choices) is None):
            return _open_item("answer_missing", item["ref_id"])
        return _open_item("answer_to_confirm", item["ref_id"], view)

    return [renew(item) for item in package.open_items]


def _ask_again(package, answer_id, view: dict | None) -> None:
    """Remove the old value from the draft. `view` is the changed answer, None after a removal."""
    ref = str(answer_id)
    package.open_items = _new_suggestions(package, ref, view)
    if not _uses(package.answers, package.facts, ref) and package.status != "approved":
        return
    lost_answers = {a["question_id"] for a in package.answers if a.get("verified_answer_id") == ref}
    lost_facts = {f["fact_id"] for f in package.facts if f.get("source_ref") == ref}
    package.answers = [
        {**a, "value": None, "source": None, "verified_answer_id": None}
        if a["question_id"] in lost_answers else a for a in package.answers]
    package.facts = [
        {**f, "source": None, "source_ref": None} if f["fact_id"] in lost_facts else f
        for f in package.facts]
    lost = lost_answers | lost_facts
    package.open_items = (
        [item for item in package.open_items if item["ref_id"] not in lost]
        + [_open_item("answer_missing", ref_id) for ref_id in sorted(lost_answers)]
        + [_open_item("fact_without_source", ref_id) for ref_id in sorted(lost_facts)])
    # `approved` changes when its Submission is cancelled
    if package.status in ("preparing", "ready"):
        package.status, package.reason_code = "needs_input", _REMOVED
        package.reason_detail = None


def ask_again_if_outdated(db, package) -> None:
    """For a draft that opens again: remove each answer that is gone or changed (AC-40).

    A fact is old if the stored answer is no longer its source. The caller commits.
    """
    stored = {str(row.id): row
              for row in db.query(VerifiedAnswer).populate_existing().all()}

    def old_answer(item):
        row = stored.get(item["verified_answer_id"])
        return row is None or _in_form(row.value, item.get("options")) != item["value"]

    def old_fact(fact):
        row = stored.get(fact["source_ref"])
        return row is None or check_facts([fact], None, [row])[0]["source"] is None

    refs = {a["verified_answer_id"] for a in package.answers
            if a.get("verified_answer_id") and old_answer(a)}
    refs |= {f["source_ref"] for f in package.facts
             if f.get("source") == "verified_answer" and old_fact(f)}
    for ref in sorted(refs):
        _ask_again(package, ref, None)


# ── Write ────────────────────────────────────────────────────────────────────

@contextmanager
def _transaction(db):
    try:
        yield
    except Exception:
        db.rollback()
        raise


def _commit(db, answer, packages=(), submission_ids=(), answer_id=None, *,
            commit=True) -> AnswerChange:
    """One commit for the answer, the packages and the queue."""
    view = _view(db, answer) if packages and answer is not None else None
    for package in packages:
        _ask_again(package, answer_id, view)
    cancelled = repo.cancel_queued(db, submission_ids, reason_code=_REMOVED, commit=commit)
    return AnswerChange(answer, cancelled)


def _set_value(db, row, value) -> tuple[list, list]:
    """Save the value with a new confirmation time. A new value makes the users ask again.

    "Ja" is the same answer as "yes": the first value stays, and nothing is cancelled (AC-09).
    """
    if yes_or_no(value) and yes_or_no(value) == yes_or_no(row.value):
        value = row.value
    users = _lock_users(db, row.id) if row.value != value else ([], [])
    repo_settings.update_answer(db, row.id, value)
    return users


def _unlink_wording(db, text, answer_id=None) -> None:
    """The newest decision of the Job Seeker counts: the wording leaves another answer."""
    query = db.query(AnswerPhrasing).filter(AnswerPhrasing.text_hash == text_hash(text))
    if answer_id is not None:
        query = query.filter(AnswerPhrasing.verified_answer_id != answer_id)
    query.delete()


def _check_country(country, answer_country) -> None:
    if country and answer_country and country != answer_country:
        raise CountryMismatch("The answer is for another country than the question")


def answer_question(db, question: FormQuestion, *, kind, value, country=None, commit=True,
                    new_id=None) -> AnswerChange:
    """Save the answer of the Job Seeker with its country, date and wording."""
    if kind in _COUNTRY_KINDS and not country:
        raise ValueError("This kind of answer must have a country")
    if kind == "language_level":
        country = None   # one answer for each language
        if repo_settings.question_language(question["text"]) is None:
            raise ValueError("The question does not name one clear language")
    text = question["text"]
    _check_country(question_country(text), country)

    with _transaction(db):
        repo_settings._lock_account(db)   # two equal requests must not make two answers
        row = _one_answer(db, kind, country, text)
        if row is None:
            known = repo_settings.find_by_phrasing(db, text)
            if known is not None and (known.kind, known.country) == (kind, country):
                row = known
        new = VerifiedAnswer(kind=kind, country=country)
        keep = bool(normalize_text(text)) and _fits(text, row or new)
        if row is None:
            if keep:
                _unlink_wording(db, text)
            row = repo_settings.create_answer(db, kind=kind, country=country, value=value,
                                              phrasing=text if keep else None, row_id=new_id)
            return _commit(db, row, commit=commit)
        users = _set_value(db, row, value)
        if keep:
            _unlink_wording(db, text, row.id)
            repo_settings.add_phrasing(db, row.id, text)
        return _commit(db, row, *users, answer_id=row.id, commit=commit)


def confirm_answer(db, question: FormQuestion, answer_id, *, commit=True) -> AnswerChange | None:
    """The one confirmation of a probable or an expired answer (AC-07)."""
    text = question["text"]
    with _transaction(db):
        row = repo_settings.get_answer(db, answer_id)
        if row is None:
            return None
        _check_country(question_country(text), row.country)
        repo_settings.update_answer(db, row.id, row.value)
        if normalize_text(text) and _fits(text, row):
            _unlink_wording(db, text, row.id)
            repo_settings.add_phrasing(db, row.id, text)
        return _commit(db, row, commit=commit)


def confirm_fact(db, text: str, *, commit=True, new_id=None) -> AnswerChange:
    """A confirmed fact is a Verified Answer with the exact text (AC-02)."""
    with _transaction(db):
        same = [r for r in repo_settings.list_answers(db, kind="fact") if r.value == text]
        row = (repo_settings.update_answer(db, same[0].id, text) if same
               else repo_settings.create_answer(db, kind="fact", value=text, row_id=new_id))
        return _commit(db, row, commit=commit)


def change_answer(db, answer_id, value) -> AnswerChange | None:
    with _transaction(db):
        repo_settings._lock_account(db)   # a result must not read the old value (AC-21)
        row = repo_settings.get_answer(db, answer_id)
        if row is None:
            return None
        users = _set_value(db, row, value)
        return _commit(db, row, *users, answer_id=row.id)


def remove_answer(db, answer_id) -> AnswerChange | None:
    with _transaction(db):
        repo_settings._lock_account(db)   # a result must not read a removed answer (AC-21)
        if repo_settings.get_answer(db, answer_id) is None:
            return None
        users = _lock_users(db, answer_id)
        repo_settings.delete_answer(db, answer_id)
        return _commit(db, None, *users, answer_id=answer_id)
