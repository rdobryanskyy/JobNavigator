"""Data access for apply_settings, Verified Answer and the Blocklist.

The account scoping of the ORM selects the rows, so a row of another account looks absent.
The functions flush and do not commit: the caller owns the transaction.
Do not log answers, companies or titles here.
"""
import re
import uuid

from sqlalchemy.exc import IntegrityError

from backend.accounts.context import resolve_account
from backend.apply.domain.companies import company_key
from backend.apply.domain.conditions import DAILY_LIMIT_RANGE, MIN_SCORE_RANGE, validate_send_limits
from backend.apply.domain.questions import question_kind
from backend.apply.domain.text import normalize_text, text_hash
from backend.models.db import (
    Account, AnswerPhrasing, ApplySettings, BlocklistEntry, CompanyConfirmation, VerifiedAnswer,
    utcnow,
)

_SETTINGS_FIELDS = frozenset({
    "sending_stopped_at", "unattended_enabled_at", "unattended_off_reason", "min_score",
    "daily_limit", "allowed_ats", "trial_run_since", "no_current_employer_confirmed_at",
    "persona_copied_at"})
_MANY_ANSWERS_KINDS = frozenset({"fact", "other"})   # OQ-08
_ADDED_KINDS = frozenset({"related", "other"})       # the employer has its own function

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})
# "code:names" in English and German, the same languages as in domain/questions.py
_LANGUAGE_NAMES = """
de:german|deutsch       en:english|englisch       fr:french|franzoesisch
es:spanish|spanisch     it:italian|italienisch    nl:dutch|niederlaendisch
pl:polish|polnisch      ru:russian|russisch       uk:ukrainian|ukrainisch
pt:portuguese|portugiesisch  tr:turkish|tuerkisch  ar:arabic|arabisch
zh:chinese|mandarin|chinesisch  yue:cantonese     ja:japanese|japanisch
sv:swedish|schwedisch   da:danish|daenisch        no:norwegian|norwegisch
fi:finnish|finnisch     cs:czech|tschechisch      sk:slovak|slowakisch
sl:slovenian|slowenisch hu:hungarian|ungarisch    ro:romanian|rumaenisch
bg:bulgarian|bulgarisch hr:croatian|kroatisch     sr:serbian|serbisch
bs:bosnian|bosnisch     sq:albanian|albanisch     el:greek|griechisch
lt:lithuanian|litauisch lv:latvian|lettisch       et:estonian|estnisch
he:hebrew|hebraeisch    hi:hindi                  ur:urdu
ko:korean|koreanisch    vi:vietnamese|vietnamesisch  th:thai|thailaendisch
id:indonesian|indonesisch  fa:persian|farsi|persisch  ca:catalan|katalanisch
"""
_LANGUAGE_CODES = {name: entry.split(":")[0] for entry in _LANGUAGE_NAMES.split()
                   for name in entry.split(":")[1].split("|")}
_LANGUAGE_NAME = re.compile(
    r"\b(" + "|".join(_LANGUAGE_CODES) + r")(?:kenntnisse|niveau|en? sprache)?\b")


class AnswerExists(Exception):
    """A route gives apply.answer_exists."""

    def __init__(self, answer_id):
        super().__init__("A Verified Answer of this kind and country exists")
        self.answer_id = answer_id


class BlocklistDuplicate(Exception):
    def __init__(self, entry_id):
        super().__init__("The company is on the Blocklist")
        self.entry_id = entry_id


def _first(db, model, *criteria):
    return db.query(model).filter(*criteria).first()


def _keep(db, model, row_id) -> bool:
    """True if the row exists. No other request can delete it before the end of the transaction."""
    return db.query(model.id).filter(model.id == row_id).with_for_update(
        read=True, key_share=True).first() is not None


def _insert(db, row, find_winner):
    """(row, True), or (the row of a request at the same time, False)."""
    try:
        with db.begin_nested():
            db.add(row)
    except IntegrityError:
        winner = find_winner()
        if winner is None:
            raise
        return winner, False
    return row, True


def _lock_account(db) -> None:
    """One write at a time for rules that have no unique index. SQLite ignores the lock."""
    db.query(Account.id).filter(Account.id == resolve_account(db)).with_for_update(
        key_share=True).first()


# ── apply_settings ───────────────────────────────────────────────────────────

def get_settings(db):
    return db.query(ApplySettings).first()


def save_settings(db, **changes):
    """Create or change the row of the account. ValueError: a limit is out of range."""
    unknown = set(changes) - _SETTINGS_FIELDS
    if unknown:
        raise TypeError(f"Unknown settings: {', '.join(sorted(unknown))}")
    validate_send_limits(changes.get("min_score", MIN_SCORE_RANGE[0]),
                         changes.get("daily_limit", DAILY_LIMIT_RANGE[0]))
    row = get_settings(db)
    if row is None:
        row, created = _insert(db, ApplySettings(**changes), lambda: get_settings(db))
        if created:
            return row
    for name, value in changes.items():
        setattr(row, name, value)
    db.flush()
    return row


# ── Verified Answer ──────────────────────────────────────────────────────────

def question_language(text: str) -> str | None:
    """The language that a language level question asks about, or None if not clear."""
    if question_kind(text) != "language_level":
        return None
    folded = normalize_text(text).translate(_UMLAUTS)
    codes = {_LANGUAGE_CODES[name] for name in _LANGUAGE_NAME.findall(folded)}
    return codes.pop() if len(codes) == 1 else None


def get_answer(db, answer_id):
    return _first(db, VerifiedAnswer, VerifiedAnswer.id == answer_id)


def list_answers(db, *, kind=None, country=None) -> list:
    query = db.query(VerifiedAnswer)
    if kind is not None:
        query = query.filter(VerifiedAnswer.kind == kind)
    if country is not None:
        query = query.filter(VerifiedAnswer.country == country)
    return query.order_by(VerifiedAnswer.created_at).all()


def _answers_of(db, kind, country):
    """`country=None` selects the answers without a country."""
    return db.query(VerifiedAnswer).filter(VerifiedAnswer.kind == kind,
                                           VerifiedAnswer.country == country)


def _languages(db, answer_id) -> set:
    return {question_language(p.text) for p in list_phrasings(db, answer_id)} or {None}


def _same_answer(db, kind, country, phrasing):
    """The answer that does not permit a second one, or None."""
    if kind in _MANY_ANSWERS_KINDS:
        return None
    rows = _answers_of(db, kind, country).all()
    if kind == "language_level":
        language = question_language(phrasing or "")
        rows = [row for row in rows if language in _languages(db, row.id)]
    return rows[0] if rows else None


def create_answer(db, *, kind, value, country=None, phrasing=None, lang=None, row_id=None):
    """AnswerExists: the account has this answer already, or the wording leads to an answer."""
    if phrasing is not None and not normalize_text(phrasing):
        raise ValueError("The phrasing has no words")
    _lock_account(db)
    existing = (_same_answer(db, kind, country, phrasing)
                or (phrasing is not None and find_by_phrasing(db, phrasing)))
    if existing:
        raise AnswerExists(existing.id)
    row, created = _insert(
        db, VerifiedAnswer(id=row_id or uuid.uuid4(), kind=kind, country=country, value=value),
        lambda: _answers_of(db, kind, country).first())
    if not created:
        raise AnswerExists(row.id)
    if phrasing is not None:
        saved = add_phrasing(db, row.id, phrasing, lang)
        if saved.verified_answer_id != row.id:  # another request saved the wording first
            raise AnswerExists(saved.verified_answer_id)
    return row


def update_answer(db, answer_id, value):
    """Each call is a new confirmation (AC-07). None: no such answer."""
    row = get_answer(db, answer_id)
    if row is None:
        return None
    row.value, row.confirmed_at = value, utcnow()
    db.flush()
    return row


def delete_answer(db, answer_id) -> bool:
    row = get_answer(db, answer_id)
    if row is None:
        return False
    db.query(AnswerPhrasing).filter(AnswerPhrasing.verified_answer_id == answer_id).delete()
    db.delete(row)
    db.flush()
    return True


# ── Phrasings ────────────────────────────────────────────────────────────────

def _phrasing(db, digest):
    return _first(db, AnswerPhrasing, AnswerPhrasing.text_hash == digest)


def add_phrasing(db, answer_id, text, lang=None):
    """One wording leads to one answer: a wording that exists keeps its answer.

    Gives the phrasing row, or None if there is no such answer.
    """
    if not normalize_text(text):
        raise ValueError("The phrasing has no words")
    if not _keep(db, VerifiedAnswer, answer_id):
        return None
    digest = text_hash(text)
    existing = _phrasing(db, digest)
    if existing is not None:
        return existing
    row = AnswerPhrasing(verified_answer_id=answer_id, text=text, text_hash=digest, lang=lang)
    return _insert(db, row, lambda: _phrasing(db, digest))[0]


def list_phrasings(db, answer_id) -> list:
    return (db.query(AnswerPhrasing).filter(AnswerPhrasing.verified_answer_id == answer_id)
            .order_by(AnswerPhrasing.created_at).all())


def find_by_phrasing(db, text):
    """The answer of this wording, without case and punctuation (AC-07), or None."""
    if not normalize_text(text):
        return None
    row = _phrasing(db, text_hash(text))
    return get_answer(db, row.verified_answer_id) if row else None


# ── Blocklist ────────────────────────────────────────────────────────────────

def _key_of(name: str) -> str:
    key = company_key(name)
    if not key:
        raise ValueError("The company name is empty or has only a legal form")
    return key


def _entry_by_key(db, key):
    return _first(db, BlocklistEntry, BlocklistEntry.name_key == key)


def _insert_entry(db, name, key, kind):
    row = BlocklistEntry(name=name.strip(), name_key=key, kind=kind)
    row, created = _insert(db, row, lambda: _entry_by_key(db, key))
    if not created:
        raise BlocklistDuplicate(row.id)
    return row


def add_blocklist_entry(db, *, name, kind):
    if kind not in _ADDED_KINDS:
        raise ValueError("The kind must be 'related' or 'other'")
    key = _key_of(name)
    _lock_account(db)
    existing = _entry_by_key(db, key)
    if existing is not None:
        raise BlocklistDuplicate(existing.id)
    return _insert_entry(db, name, key, kind)


def get_blocklist_entry(db, entry_id):
    return _first(db, BlocklistEntry, BlocklistEntry.id == entry_id)


def list_blocklist(db) -> list:
    return db.query(BlocklistEntry).order_by(BlocklistEntry.created_at).all()


def delete_blocklist_entry(db, entry_id) -> bool:
    row = get_blocklist_entry(db, entry_id)
    if row is None:
        return False
    db.query(CompanyConfirmation).filter(
        CompanyConfirmation.blocklist_entry_id == entry_id).delete()
    db.delete(row)
    db.flush()
    return True


# ── Current employer (AC-18) ─────────────────────────────────────────────────

def get_current_employer(db):
    return _first(db, BlocklistEntry, BlocklistEntry.kind == "current_employer")


def set_current_employer(db, name, related=()):
    """Replace the employer and add the related companies, all or nothing."""
    key = _key_of(name)
    others = {_key_of(other): other for other in related}
    others.pop(key, None)
    _lock_account(db)
    with db.begin_nested():
        old = get_current_employer(db)
        if old is not None and old.name_key != key:
            if old.name_key in others:
                old.kind = "related"
            else:
                delete_blocklist_entry(db, old.id)
        employer = _entry_by_key(db, key)
        if employer is None:
            employer = _insert_entry(db, name, key, "current_employer")
        else:
            employer.name, employer.kind = name.strip(), "current_employer"
        for other_key, other in others.items():
            if _entry_by_key(db, other_key) is None:
                _insert_entry(db, other, other_key, "related")
        save_settings(db, no_current_employer_confirmed_at=None)
    return employer


def set_no_current_employer(db):
    _lock_account(db)
    old = get_current_employer(db)
    if old is not None:
        delete_blocklist_entry(db, old.id)
    return save_settings(db, no_current_employer_confirmed_at=utcnow())


# ── Company confirmations (AC-17) ────────────────────────────────────────────

def _confirmation(db, entry_id, key):
    return _first(db, CompanyConfirmation, CompanyConfirmation.blocklist_entry_id == entry_id,
                  CompanyConfirmation.company_key == key)


def confirm_different_company(db, entry_id, company):
    """Save "this is a different company". None: no such Blocklist entry."""
    key = _key_of(company)
    if not _keep(db, BlocklistEntry, entry_id):
        return None
    existing = _confirmation(db, entry_id, key)
    if existing is not None:
        return existing
    row = CompanyConfirmation(blocklist_entry_id=entry_id, company_key=key)
    return _insert(db, row, lambda: _confirmation(db, entry_id, key))[0]


def is_different_company_confirmed(db, entry_id, company) -> bool:
    return _confirmation(db, entry_id, company_key(company)) is not None
