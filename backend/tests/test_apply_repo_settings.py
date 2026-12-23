"""automatic-application T6: data access for settings, Verified Answer and Blocklist.

backend/apply/repo_settings.py uses the repository pattern of the repo: each function gets a
session, and the account scoping of the ORM selects the rows. A row of another account looks
absent: a read gives None, [] or False, and a write changes nothing. The import is in the
`repo` fixture, so each test fails alone while the module does not exist.
"""
import importlib
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, event, insert
from sqlalchemy.orm import Session

from backend.accounts.context import unscoped, use_account
from backend.tests.test_apply_models_settings import PG_URL, pg_schema  # noqa: F401 (fixture)

DE_GERMAN = "Wie gut sind Ihre Deutschkenntnisse?"
EN_GERMAN = "What is your German language level?"
EN_ENGLISH = "What is your English language level?"
PERMIT_DE = "Do you have a work permit for Germany?"


@pytest.fixture
def repo():
    return importlib.import_module("backend.apply.repo_settings")


@pytest.fixture
def db(test_db):
    return test_db


@pytest.fixture
def member(db):
    """The id of a second account. The test itself runs as the owner."""
    from backend.models.db import Account
    account = Account(name="Partner", role="member")
    db.add(account)
    db.commit()
    return account.id


def _as(account_id, db):
    return use_account(account_id, session=db)


def _count(db, name):
    from backend.models import db as models
    with unscoped():
        return db.query(getattr(models, name)).count()


def _utc(moment):
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _answer(repo, db, kind="work_permit", country="DE", value="yes", **kw):
    """Create an answer and return its id."""
    row = repo.create_answer(db, kind=kind, country=country, value=value, **kw)
    db.commit()
    return row.id


def _entry(repo, db, name="Example GmbH", kind="other"):
    row = repo.add_blocklist_entry(db, name=name, kind=kind)
    db.commit()
    return row.id


def _names(rows):
    return sorted(row.name for row in rows)


# ── apply_settings ───────────────────────────────────────────────────────────

def test_an_account_without_a_row_has_no_settings(repo, db):
    assert repo.get_settings(db) is None


def test_first_save_makes_one_row_with_the_defaults(repo, db):
    repo.save_settings(db, min_score=85)
    db.commit()
    row = repo.get_settings(db)
    assert (row.min_score, row.daily_limit, row.allowed_ats) == (85, 5, [])
    assert row.unattended_enabled_at is None and row.sending_stopped_at is None
    assert _count(db, "ApplySettings") == 1


def test_save_changes_only_the_given_values(repo, db):
    stopped = datetime.now(timezone.utc)
    repo.save_settings(db, min_score=90, daily_limit=3, allowed_ats=["greenhouse"])
    repo.save_settings(db, sending_stopped_at=stopped)
    db.commit()
    row = repo.get_settings(db)
    assert (row.min_score, row.daily_limit, row.allowed_ats) == (90, 3, ["greenhouse"])
    assert _utc(row.sending_stopped_at) == stopped
    repo.save_settings(db, sending_stopped_at=None)
    db.commit()
    assert repo.get_settings(db).sending_stopped_at is None
    assert _count(db, "ApplySettings") == 1


@pytest.mark.parametrize("changes", [{"min_score": 69}, {"min_score": 101},
                                     {"daily_limit": 0}, {"daily_limit": 11}])
def test_a_send_limit_out_of_range_saves_nothing(repo, db, changes):
    repo.save_settings(db, min_score=85, daily_limit=4)
    db.commit()
    with pytest.raises(ValueError):
        repo.save_settings(db, allowed_ats=["greenhouse"], **changes)
    db.rollback()
    row = repo.get_settings(db)
    assert (row.min_score, row.daily_limit, row.allowed_ats) == (85, 4, [])


def test_settings_of_another_account_look_absent(repo, db, member):
    repo.save_settings(db, min_score=95)
    db.commit()
    with _as(member, db):
        assert repo.get_settings(db) is None
        repo.save_settings(db, daily_limit=2)
        db.commit()
        row = repo.get_settings(db)
        assert (row.min_score, row.daily_limit) == (80, 2)
    own = repo.get_settings(db)
    assert (own.min_score, own.daily_limit) == (95, 5)


def test_save_cannot_name_an_account(repo, db, member):
    with pytest.raises((TypeError, ValueError)):
        repo.save_settings(db, account_id=member, min_score=90)
    db.rollback()
    with _as(member, db):
        assert repo.get_settings(db) is None


# ── verified_answers ─────────────────────────────────────────────────────────

def test_create_and_read_an_answer(repo, db):
    before = datetime.now(timezone.utc) - timedelta(seconds=5)
    answer_id = _answer(repo, db)
    row = repo.get_answer(db, answer_id)
    assert (row.kind, row.country, row.value, row.origin) == ("work_permit", "DE", "yes",
                                                              "job_seeker")
    assert _utc(row.confirmed_at) >= before


def test_list_answers_filters_by_kind_and_country(repo, db):
    de = _answer(repo, db)
    us = _answer(repo, db, country="US", value="no")
    salary = _answer(repo, db, kind="salary", country=None, value="70000")
    assert {r.id for r in repo.list_answers(db)} == {de, us, salary}
    assert {r.id for r in repo.list_answers(db, kind="work_permit")} == {de, us}
    assert [r.id for r in repo.list_answers(db, kind="work_permit", country="US")] == [us]


def test_update_saves_the_value_and_starts_the_time_again(repo, db):
    """AC-07: the same value is a new confirmation."""
    answer_id = _answer(repo, db, kind="salary", country=None, value="70000")
    old = datetime.now(timezone.utc) - timedelta(days=100)
    repo.get_answer(db, answer_id).confirmed_at = old
    db.commit()
    assert repo.update_answer(db, answer_id, "70000") is not None
    db.commit()
    assert _utc(repo.get_answer(db, answer_id).confirmed_at) > old + timedelta(days=99)
    repo.update_answer(db, answer_id, "75000")
    db.commit()
    assert repo.get_answer(db, answer_id).value == "75000"


def test_delete_removes_the_answer_and_its_phrasings(repo, db):
    answer_id = _answer(repo, db, phrasing=PERMIT_DE, lang="en")
    kept = _answer(repo, db, country="US", phrasing="Do you have a work permit for the USA?")
    assert repo.delete_answer(db, answer_id) is True
    db.commit()
    assert repo.get_answer(db, answer_id) is None
    assert repo.find_by_phrasing(db, PERMIT_DE) is None
    assert _count(db, "AnswerPhrasing") == 1
    assert repo.get_answer(db, kept) is not None
    assert repo.delete_answer(db, answer_id) is False


def test_an_unknown_answer_is_absent(repo, db):
    missing = uuid.uuid4()
    assert repo.get_answer(db, missing) is None
    assert repo.update_answer(db, missing, "x") is None
    assert repo.delete_answer(db, missing) is False


def test_answers_of_another_account_look_absent(repo, db, member):
    answer_id = _answer(repo, db, phrasing=PERMIT_DE, lang="en")
    with _as(member, db):
        assert repo.get_answer(db, answer_id) is None
        assert repo.list_answers(db) == []
        assert repo.list_answers(db, kind="work_permit", country="DE") == []
        assert repo.list_phrasings(db, answer_id) == []
        assert repo.find_by_phrasing(db, PERMIT_DE) is None
        assert repo.update_answer(db, answer_id, "no") is None
        assert repo.delete_answer(db, answer_id) is False
        assert repo.add_phrasing(db, answer_id, "Another question?") is None
        db.commit()
    assert repo.get_answer(db, answer_id).value == "yes"
    assert [p.text for p in repo.list_phrasings(db, answer_id)] == [PERMIT_DE]
    assert _count(db, "AnswerPhrasing") == 1


def test_another_account_can_save_the_same_kind_and_phrasing(repo, db, member):
    mine = _answer(repo, db, phrasing=PERMIT_DE)
    with _as(member, db):
        theirs = _answer(repo, db, value="no", phrasing=PERMIT_DE)
        assert repo.find_by_phrasing(db, PERMIT_DE).id == theirs
    assert repo.find_by_phrasing(db, PERMIT_DE).id == mine


# ── Duplicates (apply.answer_exists, OQ-08) ──────────────────────────────────

def _refused(repo, db, existing_id, **kw):
    with pytest.raises(repo.AnswerExists) as error:
        repo.create_answer(db, **kw)
    assert error.value.answer_id == existing_id   # openapi: details.verified_answer_id
    db.rollback()


@pytest.mark.parametrize("kind", ["work_permit", "work_permit_type", "visa_sponsorship_now",
                                  "visa_sponsorship_future", "salary", "notice_period",
                                  "start_date"])
@pytest.mark.parametrize("country", [None, "DE"])
def test_a_second_answer_of_one_kind_and_country_is_refused(repo, db, kind, country):
    first = _answer(repo, db, kind=kind, country=country, value="first")
    _refused(repo, db, first, kind=kind, country=country, value="second")
    assert [r.value for r in repo.list_answers(db)] == ["first"]


def test_each_country_has_its_own_answer(repo, db):
    """AC-32."""
    ids = {_answer(repo, db, country=c) for c in ("DE", "US", None)}
    assert {r.id for r in repo.list_answers(db)} == ids


@pytest.mark.parametrize("kind,country", [("fact", None), ("other", None), ("other", "DE")])
def test_two_facts_and_two_other_answers_are_permitted(repo, db, kind, country):
    _answer(repo, db, kind=kind, country=country, value="first")
    _answer(repo, db, kind=kind, country=country, value="second")
    assert sorted(r.value for r in repo.list_answers(db)) == ["first", "second"]


def test_a_second_level_of_one_language_is_refused(repo, db):
    """German and English wordings of one language are one question (AC-09)."""
    first = _answer(repo, db, kind="language_level", country=None, value="C1",
                    phrasing=EN_GERMAN, lang="en")
    _refused(repo, db, first, kind="language_level", country=None, value="B2",
             phrasing=DE_GERMAN, lang="de")
    assert repo.find_by_phrasing(db, DE_GERMAN) is None
    assert _count(db, "VerifiedAnswer") == 1 and _count(db, "AnswerPhrasing") == 1


def test_each_language_has_its_own_level(repo, db):
    german = _answer(repo, db, kind="language_level", country=None, value="B2",
                     phrasing=EN_GERMAN)
    english = _answer(repo, db, kind="language_level", country=None, value="C1",
                      phrasing=EN_ENGLISH)
    assert repo.find_by_phrasing(db, EN_GERMAN).id == german
    assert repo.find_by_phrasing(db, EN_ENGLISH).id == english


def test_one_language_has_one_name_in_both_wordings(repo):
    german = repo.question_language(EN_GERMAN)
    assert german
    assert repo.question_language(DE_GERMAN) == german
    english = repo.question_language("Wie gut sind Ihre Englischkenntnisse?")
    assert english and english != german
    assert repo.question_language(EN_ENGLISH) == english


@pytest.mark.parametrize("wording", [
    "What is your language level?",
    "What is your level of German and English?",
    "How well do you know German tax law?",
    "What is your salary expectation?",
    "",
])
def test_a_wording_without_one_clear_language_gives_none(repo, wording):
    assert repo.question_language(wording) is None


# ── answer_phrasings ─────────────────────────────────────────────────────────

def test_a_phrasing_matches_without_case_and_punctuation(repo, db):
    """AC-07."""
    answer_id = _answer(repo, db)
    repo.add_phrasing(db, answer_id, PERMIT_DE, "en")
    db.commit()
    assert repo.find_by_phrasing(db, "do you have a WORK permit, for Germany").id == answer_id
    assert repo.find_by_phrasing(db, "Do you have a work permit for Austria?") is None
    assert [(p.text, p.lang) for p in repo.list_phrasings(db, answer_id)] == [(PERMIT_DE, "en")]


def test_the_same_phrasing_is_saved_one_time(repo, db):
    answer_id = _answer(repo, db, phrasing=PERMIT_DE)
    assert repo.add_phrasing(db, answer_id, PERMIT_DE.upper()) is not None
    db.commit()
    assert len(repo.list_phrasings(db, answer_id)) == 1


@pytest.mark.parametrize("first,second", [
    (("fact", None), ("fact", None)), (("other", None), ("other", None)),
    (("salary", None), ("salary", "DE")),
], ids=["fact", "other", "second-country"])
def test_a_wording_with_an_answer_refuses_a_second_answer(repo, db, first, second):
    """AC-07: without the error, the question keeps the old answer and nobody sees it."""
    wording = "Do you have a driver's license?"
    answer_id = _answer(repo, db, *first, value="no", phrasing=wording)
    with pytest.raises(repo.AnswerExists) as error:
        repo.create_answer(db, kind=second[0], country=second[1], value="yes",
                           phrasing=wording.upper())
    assert error.value.answer_id == answer_id
    db.rollback()
    assert [r.value for r in repo.list_answers(db)] == ["no"]


def test_a_phrasing_needs_an_answer_that_exists(repo, db):
    assert repo.add_phrasing(db, uuid.uuid4(), PERMIT_DE) is None
    db.commit()
    assert _count(db, "AnswerPhrasing") == 0


# ── blocklist_entries ────────────────────────────────────────────────────────

def test_add_read_and_delete_an_entry(repo, db):
    entry_id = _entry(repo, db, "Sample AG", "related")
    row = repo.get_blocklist_entry(db, entry_id)
    assert (row.name, row.name_key, row.kind) == ("Sample AG", "sample", "related")
    assert [r.id for r in repo.list_blocklist(db)] == [entry_id]
    assert repo.delete_blocklist_entry(db, entry_id) is True
    db.commit()
    assert repo.list_blocklist(db) == [] and repo.get_blocklist_entry(db, entry_id) is None
    assert repo.delete_blocklist_entry(db, entry_id) is False


def test_the_same_company_is_added_one_time(repo, db):
    """AC-17: legal form, country and case do not count."""
    _entry(repo, db, "Example GmbH")
    with pytest.raises(repo.BlocklistDuplicate):
        repo.add_blocklist_entry(db, name="EXAMPLE Deutschland AG", kind="related")
    db.rollback()
    assert _names(repo.list_blocklist(db)) == ["Example GmbH"]


@pytest.mark.parametrize("name,kind", [("", "other"), ("   ", "other"), ("GmbH", "other"),
                                       ("Sample AG", "current_employer"),
                                       ("Sample AG", "friend")])
def test_a_bad_entry_is_refused(repo, db, name, kind):
    """openapi BlocklistEntryCreate: only `related` and `other`."""
    with pytest.raises(ValueError):
        repo.add_blocklist_entry(db, name=name, kind=kind)
    db.rollback()
    assert repo.list_blocklist(db) == []


def test_blocklist_of_another_account_looks_absent(repo, db, member):
    entry_id = _entry(repo, db)
    with _as(member, db):
        assert repo.list_blocklist(db) == []
        assert repo.get_blocklist_entry(db, entry_id) is None
        assert repo.delete_blocklist_entry(db, entry_id) is False
        db.commit()
        _entry(repo, db)   # the same company is free for this account
    assert [r.id for r in repo.list_blocklist(db)] == [entry_id]


# ── Current employer (AC-18) ─────────────────────────────────────────────────

def _state(repo, db):
    """(name of the current employer, the "no current employer" confirmation)."""
    employer = repo.get_current_employer(db)
    settings = repo.get_settings(db)
    return (employer.name if employer else None,
            settings.no_current_employer_confirmed_at if settings else None)


def test_a_new_account_has_no_answer_about_the_employer(repo, db):
    assert _state(repo, db) == (None, None)


def test_set_the_employer_with_related_companies(repo, db):
    _entry(repo, db, "Old Entry AG")
    repo.set_current_employer(db, "Example GmbH", ["Example Holding SE"])
    db.commit()
    assert _state(repo, db) == ("Example GmbH", None)
    assert {(r.name, r.kind) for r in repo.list_blocklist(db)} == {
        ("Old Entry AG", "other"), ("Example GmbH", "current_employer"),
        ("Example Holding SE", "related")}


def test_a_new_employer_replaces_the_old_one(repo, db):
    repo.set_current_employer(db, "Example GmbH", ["Example Holding SE"])
    repo.set_current_employer(db, "Sample AG")
    db.commit()
    assert _state(repo, db)[0] == "Sample AG"
    assert _names(repo.list_blocklist(db)) == ["Example Holding SE", "Sample AG"]


def test_an_entry_that_exists_can_become_the_employer(repo, db):
    _entry(repo, db, "Example GmbH")
    _entry(repo, db, "Sample AG")
    repo.set_current_employer(db, "Example GmbH", ["Sample AG"])
    db.commit()
    assert _state(repo, db)[0] == "Example GmbH"
    assert len(repo.list_blocklist(db)) == 2


def test_no_current_employer_removes_the_entry_and_sets_the_time(repo, db):
    repo.set_current_employer(db, "Example GmbH", ["Example Holding SE"])
    repo.set_no_current_employer(db)
    db.commit()
    name, confirmed_at = _state(repo, db)
    assert name is None and confirmed_at is not None
    assert _names(repo.list_blocklist(db)) == ["Example Holding SE"]
    repo.set_current_employer(db, "Sample AG")
    db.commit()
    assert _state(repo, db) == ("Sample AG", None)


def test_delete_of_the_employer_leaves_no_answer(repo, db):
    repo.set_current_employer(db, "Example GmbH")
    db.commit()
    repo.delete_blocklist_entry(db, repo.get_current_employer(db).id)
    db.commit()
    assert _state(repo, db) == (None, None)


def test_a_bad_related_name_saves_nothing(repo, db):
    """openapi setCurrentEmployer: all changes are one transaction."""
    repo.set_current_employer(db, "Example GmbH")
    db.commit()
    with pytest.raises(ValueError):
        repo.set_current_employer(db, "Sample AG", ["Sample Holding SE", "  "])
    db.rollback()
    assert _state(repo, db) == ("Example GmbH", None)
    assert _names(repo.list_blocklist(db)) == ["Example GmbH"]


def test_the_employer_of_another_account_looks_absent(repo, db, member):
    repo.set_current_employer(db, "Example GmbH")
    db.commit()
    with _as(member, db):
        assert _state(repo, db) == (None, None)
        repo.set_no_current_employer(db)
        db.commit()
    assert _state(repo, db) == ("Example GmbH", None)


# ── company_confirmations (AC-17) ────────────────────────────────────────────

def test_a_confirmation_counts_for_one_entry_and_one_company(repo, db):
    first = _entry(repo, db, "Example GmbH")
    second = _entry(repo, db, "Sample AG")
    assert repo.is_different_company_confirmed(db, first, "Exemple GmbH") is False
    repo.confirm_different_company(db, first, "Exemple GmbH")
    repo.confirm_different_company(db, first, "EXEMPLE AG")   # the same company again
    db.commit()
    assert repo.is_different_company_confirmed(db, first, "Exemple SE") is True
    assert repo.is_different_company_confirmed(db, first, "Examples GmbH") is False
    assert repo.is_different_company_confirmed(db, second, "Exemple GmbH") is False
    assert _count(db, "CompanyConfirmation") == 1


def test_delete_of_an_entry_removes_its_confirmations(repo, db):
    entry_id = _entry(repo, db)
    repo.confirm_different_company(db, entry_id, "Exemple GmbH")
    repo.delete_blocklist_entry(db, entry_id)
    db.commit()
    assert _count(db, "CompanyConfirmation") == 0


def test_a_confirmation_needs_a_company_name(repo, db):
    entry_id = _entry(repo, db)
    with pytest.raises(ValueError):
        repo.confirm_different_company(db, entry_id, "GmbH")
    db.rollback()
    assert _count(db, "CompanyConfirmation") == 0


def test_confirmations_of_another_account_look_absent(repo, db, member):
    entry_id = _entry(repo, db)
    repo.confirm_different_company(db, entry_id, "Exemple GmbH")
    db.commit()
    with _as(member, db):
        assert repo.is_different_company_confirmed(db, entry_id, "Exemple GmbH") is False
        assert repo.confirm_different_company(db, entry_id, "Another GmbH") is None
        db.commit()
    assert _count(db, "CompanyConfirmation") == 1


# ── Logs ─────────────────────────────────────────────────────────────────────

def test_no_answer_and_no_company_goes_to_the_log(repo, db, caplog):
    caplog.set_level(logging.DEBUG, logger="jobnavigator")
    answer_id = _answer(repo, db, value="SECRET-VALUE", phrasing="SECRET-QUESTION?")
    repo.update_answer(db, answer_id, "SECRET-NEW")
    with pytest.raises(repo.AnswerExists):
        repo.create_answer(db, kind="work_permit", country="DE", value="SECRET-TWO")
    db.rollback()
    entry_id = _entry(repo, db, "SECRET-COMPANY GmbH")
    repo.confirm_different_company(db, entry_id, "SECRET-OTHER GmbH")
    db.commit()
    assert "secret" not in caplog.text.lower()


# ── Two requests at the same time ────────────────────────────────────────────
# A second connection commits the same row after the check of the repo and before its write.

@pytest.fixture
def race(tmp_path):
    """(session, competitor) on a SQLite file, because memory has only one connection."""
    from backend.models import db as m
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    models = (m.Account, m.ApplySettings, m.VerifiedAnswer, m.AnswerPhrasing, m.BlocklistEntry)
    m.Base.metadata.create_all(engine, tables=[model.__table__ for model in models])
    account_id = uuid.uuid4()
    with engine.begin() as connection:
        connection.execute(insert(m.Account.__table__).values(id=account_id, name="Owner",
                                                              role="owner"))
    session = Session(engine)

    def competitor(model, **values):
        """Before the next write of a `model` row, commit this row. Return the ids."""
        row_id, done = uuid.uuid4(), []

        def _commit_first(*_):
            if not done and any(isinstance(row, model) for row in session.new):
                done.append(row_id)
                with engine.begin() as connection:
                    connection.execute(insert(model.__table__).values(
                        id=row_id, account_id=account_id, **values))

        event.listen(session, "before_flush", _commit_first)
        return row_id, done

    with use_account(account_id):
        yield session, competitor
    session.close()
    engine.dispose()


def test_two_equal_answers_at_the_same_time_give_the_domain_error(repo, race):
    from backend.models.db import VerifiedAnswer
    session, competitor = race
    winner, done = competitor(VerifiedAnswer, kind="work_permit", country="DE", value="first")
    with pytest.raises(repo.AnswerExists) as error:
        repo.create_answer(session, kind="work_permit", country="DE", value="second")
        session.commit()
    assert done and error.value.answer_id == winner
    session.rollback()
    assert [r.value for r in repo.list_answers(session)] == ["first"]


def test_two_equal_entries_at_the_same_time_give_the_domain_error(repo, race):
    from backend.models.db import BlocklistEntry
    session, competitor = race
    _, done = competitor(BlocklistEntry, name="Example GmbH", name_key="example", kind="other")
    with pytest.raises(repo.BlocklistDuplicate):
        repo.add_blocklist_entry(session, name="Example AG", kind="related")
        session.commit()
    assert done
    session.rollback()
    assert _names(repo.list_blocklist(session)) == ["Example GmbH"]


def test_two_first_saves_of_settings_keep_one_row(repo, race):
    from backend.models.db import ApplySettings
    session, competitor = race
    _, done = competitor(ApplySettings, daily_limit=2)
    repo.save_settings(session, min_score=90)
    session.commit()
    assert done
    row = repo.get_settings(session)
    assert (row.min_score, row.daily_limit) == (90, 2)
    assert session.query(ApplySettings).count() == 1


# PostgreSQL only: SQLite has no row locks.

@pytest.fixture
def pg_factory(request):
    if not PG_URL:
        pytest.skip("TEST_PG_URL is not set")
    from sqlalchemy.orm import sessionmaker

    from backend.models import db as m
    engine = request.getfixturevalue("pg_schema")("jn_repo_settings")
    m.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with unscoped(), factory() as session:
        owner = m.Account(name="Owner", role="owner", color=m.ACCOUNT_COLORS[0])
        session.add(owner)
        session.commit()
        owner_id = owner.id
    with use_account(owner_id):
        yield factory, owner_id
    engine.dispose()


def _while_open(pg_factory, first, second):
    """`first` writes and has no commit yet when `second` starts. Return the result of `second`."""
    factory, owner_id = pg_factory
    outcome = []

    def run():
        with use_account(owner_id), factory() as session:
            try:
                result = second(session)
                session.commit()
                outcome.append(result)
            except Exception as error:  # noqa: BLE001
                outcome.append(error)

    with factory() as session:
        first(session)
        session.flush()
        thread = threading.Thread(target=run)
        thread.start()
        thread.join(timeout=0.7)
        session.commit()
    thread.join(timeout=10)
    return outcome[0]


@pytest.mark.parametrize("added,related", [("Example GmbH", ()), ("Second AG", ("Second AG",))])
def test_employer_and_a_new_entry_at_the_same_time_are_both_saved(repo, pg_factory, added, related):
    result = _while_open(
        pg_factory, lambda s: repo.add_blocklist_entry(s, name=added, kind="other"),
        lambda s: bool(repo.set_current_employer(s, "Example GmbH", related)))
    assert result is True
    with pg_factory[0]() as session:
        assert repo.get_current_employer(session).name == "Example GmbH"
        assert len(repo.list_blocklist(session)) == 1 + len(related)


def test_a_phrasing_for_an_answer_that_goes_away_gives_none(repo, pg_factory):
    with pg_factory[0]() as session:
        answer_id = _answer(repo, session)
    assert _while_open(pg_factory, lambda s: repo.delete_answer(s, answer_id),
                       lambda s: repo.add_phrasing(s, answer_id, PERMIT_DE)) is None


def test_a_confirmation_for_an_entry_that_goes_away_gives_none(repo, pg_factory):
    with pg_factory[0]() as session:
        entry_id = _entry(repo, session)
    assert _while_open(pg_factory, lambda s: repo.delete_blocklist_entry(s, entry_id),
                       lambda s: repo.confirm_different_company(s, entry_id, "Example AG")) is None
