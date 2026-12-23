"""automatic-application T1: settings, Verified Answer, Blocklist and confirmation columns.

The PostgreSQL tests run only when TEST_PG_URL names a temporary PostgreSQL 16. They drop and
create their own schemas there. APPLY_MIGRATIONS_DIR can name the folder of the staged SQL.
"""
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.accounts.context import unscoped, use_account

SCOPED_MODELS = ("ApplySettings", "VerifiedAnswer", "AnswerPhrasing", "BlocklistEntry",
                 "CompanyConfirmation")
MODELS = SCOPED_MODELS + ("ApplyWorkerState",)
COLUMNS = {
    "apply_settings": {"id", "account_id", "sending_stopped_at", "unattended_enabled_at",
                       "unattended_off_reason", "min_score", "daily_limit", "allowed_ats",
                       "trial_run_since", "no_current_employer_confirmed_at", "persona_copied_at",
                       "created_at", "updated_at"},
    "verified_answers": {"id", "account_id", "kind", "country", "value", "origin", "confirmed_at",
                         "created_at", "updated_at"},
    "answer_phrasings": {"id", "account_id", "verified_answer_id", "text", "text_hash", "lang",
                         "created_at"},
    "blocklist_entries": {"id", "account_id", "name", "name_key", "kind", "created_at"},
    "company_confirmations": {"id", "account_id", "blocklist_entry_id", "company_key",
                              "created_at"},
    "apply_worker_state": {"id", "last_seen_at", "last_submission_finished_at"},
}
NEW_COLUMNS = {
    "companies": ("apply_confirmed_hash", "apply_confirmed_at"),
    "resumes": ("master_confirmed_hash", "master_confirmed_at"),
}
US_AUTH = {"authorized_us": True, "work_auth_type": "citizen",
           "requires_sponsorship_now": False, "requires_sponsorship_future": False}
US_ANSWERS = {("work_permit", "yes"), ("work_permit_type", "citizen"),
              ("visa_sponsorship_now", "no"), ("visa_sponsorship_future", "no")}


def _model(name):
    from backend.models import db as m
    model = getattr(m, name, None)
    assert model is not None, f"backend.models.db has no model {name}"
    return model


def _migrate_us_answers(db):
    from backend import seed
    fn = getattr(seed, "migrate_us_answers", None)
    assert fn is not None, "backend.seed has no migrate_us_answers(db)"
    with unscoped():
        fn(db)
    db.expire_all()


@pytest.fixture
def accounts(test_db):
    from backend.models.db import Account
    owner = test_db.query(Account).filter(Account.role == "owner").one()
    member = Account(name="Partner", role="member")
    test_db.add(member)
    test_db.commit()
    return owner.id, member.id


def _add(db, account_id, row):
    with use_account(account_id):
        db.add(row)
        db.commit()
    return row


def _rejected(db, account_id, row):
    with pytest.raises(IntegrityError):
        _add(db, account_id, row)
    db.rollback()


def _persona(db, account_id, work_auth, **kw):
    from backend.models.db import Persona
    return _add(db, account_id, Persona(account_id=account_id, work_auth=dict(work_auth), **kw))


def _answers(db, account_id):
    model = _model("VerifiedAnswer")
    with unscoped():
        return db.query(model).filter(model.account_id == account_id).all()


def _settings(db, account_id):
    model = _model("ApplySettings")
    with unscoped():
        return db.query(model).filter(model.account_id == account_id).one_or_none()


def _pairs(rows):
    return {(r.kind, r.value) for r in rows}


# ── Tables and columns ───────────────────────────────────────────────────────

@pytest.mark.parametrize("table", sorted(COLUMNS))
def test_create_all_builds_the_table(test_db, table):
    insp = inspect(test_db.get_bind())
    assert table in insp.get_table_names()
    assert {c["name"] for c in insp.get_columns(table)} == COLUMNS[table]


@pytest.mark.parametrize("name", MODELS)
def test_only_the_worker_state_has_no_account(name):
    from backend.models.db import AccountScoped
    assert issubclass(_model(name), AccountScoped) == (name in SCOPED_MODELS)


@pytest.mark.parametrize("table", sorted(NEW_COLUMNS))
def test_model_has_the_confirmation_columns(table):
    from backend.models.db import Base
    columns = Base.metadata.tables[table].columns
    for name in NEW_COLUMNS[table]:
        assert name in columns.keys(), f"{table}.{name} is not mapped"
        assert columns[name].nullable and columns[name].default is None


def test_run_migrations_adds_the_confirmation_columns(test_db, monkeypatch):
    """AC-35, AC-36: an existing database gets the columns from run_migrations()."""
    from backend import seed
    seen = []
    monkeypatch.setattr(seed, "run_migration_statements",
                        lambda db, statements: seen.extend(statements) or [])
    seed.run_migrations(test_db)
    sql = [" ".join(s.split()).upper() for s in seen]
    for table, names in NEW_COLUMNS.items():
        for name in names:
            kind = "VARCHAR(64)" if name.endswith("_hash") else "TIMESTAMPTZ"
            want = f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {kind}".upper()
            assert want in sql, f"run_migrations() lacks: {want}"


# ── Defaults ─────────────────────────────────────────────────────────────────

def test_apply_settings_start_safe(test_db, accounts):
    """AC-25: score 80, limit 5, no allowed system. Sending works, Unattended Mode is off."""
    owner, _ = accounts
    row = _add(test_db, owner, _model("ApplySettings")())
    test_db.refresh(row)
    assert row.account_id == owner
    assert (row.min_score, row.daily_limit, row.allowed_ats) == (80, 5, [])
    for name in ("sending_stopped_at", "unattended_enabled_at", "unattended_off_reason",
                 "trial_run_since", "no_current_employer_confirmed_at", "persona_copied_at"):
        assert getattr(row, name) is None, name


def test_verified_answer_is_dated_and_from_the_job_seeker(test_db, accounts):
    """AC-07: the 90 days start at confirmed_at."""
    owner, _ = accounts
    row = _add(test_db, owner, _model("VerifiedAnswer")(kind="salary", value="70000 EUR"))
    test_db.refresh(row)
    assert row.origin == "job_seeker"
    assert row.confirmed_at is not None
    assert row.country is None


# ── Unique indexes ───────────────────────────────────────────────────────────

def test_one_verified_answer_for_each_kind_and_country(test_db, accounts):
    """AC-09, AC-32: a new country is a new row; a second answer for one country is refused."""
    owner, member = accounts
    Answer = _model("VerifiedAnswer")

    def row(kind="work_permit", country="DE"):
        return Answer(kind=kind, country=country, value="yes")

    _add(test_db, owner, row())
    _rejected(test_db, owner, row())
    _add(test_db, owner, row(country="US"))
    _add(test_db, member, row())
    # 'other' and "no country" are outside the partial index.
    for _ in range(2):
        _add(test_db, owner, row(kind="other"))
        _add(test_db, owner, row(country=None))
    assert len(_answers(test_db, owner)) == 6


def test_one_phrasing_leads_to_one_answer(test_db, accounts):
    """AC-07: a question text maps to one answer in one account."""
    owner, member = accounts
    Answer, Phrasing = _model("VerifiedAnswer"), _model("AnswerPhrasing")

    def phrasing(account_id):
        answer = _add(test_db, account_id, Answer(kind="other", value="yes"))
        return Phrasing(verified_answer_id=answer.id, text="Do you agree?", text_hash="a" * 64,
                        lang="en")

    _add(test_db, owner, phrasing(owner))
    _rejected(test_db, owner, phrasing(owner))
    _add(test_db, member, phrasing(member))


def test_blocklist_name_is_unique_in_one_account(test_db, accounts):
    """AC-17."""
    owner, member = accounts
    Entry = _model("BlocklistEntry")

    def entry():
        return Entry(name="Example GmbH", name_key="example", kind="current_employer")

    _add(test_db, owner, entry())
    _rejected(test_db, owner, entry())
    _add(test_db, member, entry())


def test_one_confirmation_for_each_entry_and_company(test_db, accounts):
    """AC-17: the decision applies to one pair, so a new entry needs a new decision."""
    owner, _ = accounts
    Entry, Confirmation = _model("BlocklistEntry"), _model("CompanyConfirmation")
    first = _add(test_db, owner, Entry(name="Example", name_key="example", kind="other")).id
    second = _add(test_db, owner, Entry(name="Exemple", name_key="exemple", kind="other")).id
    _add(test_db, owner, Confirmation(blocklist_entry_id=first, company_key="examples"))
    _rejected(test_db, owner, Confirmation(blocklist_entry_id=first, company_key="examples"))
    _add(test_db, owner, Confirmation(blocklist_entry_id=second, company_key="examples"))


def test_there_is_one_apply_settings_row_for_each_account(test_db, accounts):
    owner, member = accounts
    Settings = _model("ApplySettings")
    _add(test_db, owner, Settings())
    _rejected(test_db, owner, Settings())
    _add(test_db, member, Settings())


# ── Copy of the US answers (migration 13) ────────────────────────────────────

def test_us_answers_are_copied_once_with_their_date(test_db, accounts):
    """AC-32, AC-07: the US answers stay valid, for country US only."""
    owner, member = accounts
    changed = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    persona = _persona(test_db, owner, US_AUTH, updated_at=changed)
    _persona(test_db, member, {"authorized_us": False, "work_auth_type": "visa"})

    _migrate_us_answers(test_db)
    _migrate_us_answers(test_db)

    rows = _answers(test_db, owner)
    assert len(rows) == 4
    assert _pairs(rows) == US_ANSWERS
    assert {(r.country, r.origin) for r in rows} == {("US", "persona_copy")}
    assert {r.confirmed_at.replace(tzinfo=None) for r in rows} == {changed.replace(tzinfo=None)}
    assert _pairs(_answers(test_db, member)) == {("work_permit", "no"),
                                                 ("work_permit_type", "visa")}
    assert _settings(test_db, owner).persona_copied_at is not None
    test_db.refresh(persona)
    assert persona.work_auth == US_AUTH


def test_a_deleted_us_answer_does_not_return(test_db, accounts):
    """The persona_copied_at guard: run_seeds() runs at each start."""
    owner, _ = accounts
    _persona(test_db, owner, US_AUTH)
    _migrate_us_answers(test_db)
    Answer = _model("VerifiedAnswer")
    with use_account(owner):
        test_db.delete(test_db.query(Answer).filter(Answer.kind == "work_permit").one())
        test_db.commit()

    _migrate_us_answers(test_db)

    assert _pairs(_answers(test_db, owner)) == US_ANSWERS - {("work_permit", "yes")}


def test_an_empty_persona_also_sets_the_guard(test_db, accounts):
    """A later Persona change (MCP can make it) must not create a Verified Answer (AC-28)."""
    owner, _ = accounts
    persona = _persona(test_db, owner, {})
    _migrate_us_answers(test_db)
    persona.work_auth = dict(US_AUTH)
    test_db.commit()

    _migrate_us_answers(test_db)

    assert _answers(test_db, owner) == []
    assert _settings(test_db, owner).persona_copied_at is not None


def test_a_new_account_starts_with_the_guard(test_db, accounts):
    """An account made after the migration never gets a copy, also after a Persona change (AC-28)."""
    from backend.accounts import admin
    from backend.models.db import Persona
    _, member = accounts
    admin.seed_new_account(test_db, member)
    test_db.commit()
    with use_account(member):
        test_db.query(Persona).one().work_auth = dict(US_AUTH)
        test_db.commit()

    _migrate_us_answers(test_db)

    assert _answers(test_db, member) == []


def test_an_account_without_a_persona_also_gets_the_guard(test_db, accounts):
    """The dashboard can make the Persona later."""
    _, member = accounts
    _migrate_us_answers(test_db)
    _persona(test_db, member, US_AUTH)

    _migrate_us_answers(test_db)

    assert _answers(test_db, member) == []


def test_the_copy_keeps_the_answers_and_settings_that_exist(test_db, accounts):
    owner, _ = accounts
    _add(test_db, owner, _model("ApplySettings")(min_score=90))
    _add(test_db, owner, _model("VerifiedAnswer")(kind="work_permit", country="US", value="no"))
    _persona(test_db, owner, US_AUTH)

    _migrate_us_answers(test_db)

    rows = _answers(test_db, owner)
    assert _pairs(rows) == (US_ANSWERS - {("work_permit", "yes")}) | {("work_permit", "no")}
    assert len(rows) == 4
    settings = _settings(test_db, owner)
    assert settings.min_score == 90 and settings.persona_copied_at is not None


# ── run_seeds() ──────────────────────────────────────────────────────────────

def _snapshot(db):
    db.expire_all()
    with unscoped():
        return {name: sorted(
            (tuple((c.key, str(getattr(row, c.key))) for c in type(row).__mapper__.column_attrs)
             for row in db.query(_model(name)).all())) for name in MODELS}


def test_a_second_run_seeds_changes_nothing(test_db, accounts):
    from backend import seed
    owner, _ = accounts
    _persona(test_db, owner, US_AUTH)
    seed.run_seeds()
    first = _snapshot(test_db)
    assert _pairs(_answers(test_db, owner)) == US_ANSWERS

    seed.run_seeds()

    assert _snapshot(test_db) == first


def test_a_new_install_sets_the_guard_at_the_first_start(test_db):
    """run_seeds() calls the copy after seed_persona()."""
    from backend import seed
    from backend.models.db import get_owner_id
    _model("ApplySettings")
    seed.run_seeds()
    settings = _settings(test_db, get_owner_id(test_db))
    assert settings is not None and settings.persona_copied_at is not None


# ── Copies for another account ───────────────────────────────────────────────

@pytest.mark.parametrize("table", sorted(NEW_COLUMNS))
def test_a_copied_row_starts_unconfirmed(table):
    """AC-35, AC-36: the PIN confirmation of one account is not valid in another account."""
    from backend.accounts import admin
    from backend.models.db import Company, Resume
    model = {"companies": Company, "resumes": Resume}[table]
    assert not set(NEW_COLUMNS[table]) & set(admin._columns(model))


def test_a_cloned_company_starts_unconfirmed(test_db, accounts):
    from backend.accounts import admin
    from backend.models.db import Company
    owner, member = accounts
    source = _add(test_db, owner, Company(name="Example GmbH", apply_confirmed_hash="a" * 64,
                                          apply_confirmed_at=datetime.now(timezone.utc)))
    copy = admin._company_copy(source, Company, member, [])
    assert copy.name == "Example GmbH"
    assert copy.apply_confirmed_hash is None and copy.apply_confirmed_at is None


# ── Account removal ──────────────────────────────────────────────────────────

def _one_of_each(db, account_id):
    answer = _add(db, account_id, _model("VerifiedAnswer")(kind="fact", value="x"))
    entry = _add(db, account_id, _model("BlocklistEntry")(name="X", name_key="x", kind="other"))
    _add(db, account_id, _model("ApplySettings")())
    _add(db, account_id, _model("AnswerPhrasing")(verified_answer_id=answer.id, text="q",
                                                  text_hash="b" * 64))
    _add(db, account_id, _model("CompanyConfirmation")(blocklist_entry_id=entry.id,
                                                       company_key="y"))


def test_removal_of_an_account_removes_its_rows(test_db, accounts):
    """SQLite does not enforce the cascade, so _delete_plan() must name each model."""
    from backend.accounts import admin
    owner, member = accounts
    _one_of_each(test_db, owner)
    _one_of_each(test_db, member)
    _add(test_db, owner, _model("ApplyWorkerState")(id=1))

    admin.delete_account_rows(test_db, member)

    with unscoped():
        for name in SCOPED_MODELS:
            model = _model(name)
            left = [r.account_id for r in test_db.query(model).all()]
            assert left == [owner], f"{name}: {left}"
        assert test_db.query(_model("ApplyWorkerState")).count() == 1


# ── PostgreSQL 16 ────────────────────────────────────────────────────────────

PG_URL = os.getenv("TEST_PG_URL")
MIGRATIONS = Path(os.getenv("APPLY_MIGRATIONS_DIR") or Path(__file__).resolve().parents[2]
                  / "docs/features/automatic-application/migrations")
ORDINALS = ("01", "02", "03", "04", "05", "10", "11", "12", "13")


def _sql(ordinal, direction):
    (path,) = MIGRATIONS.glob(f"{ordinal}_*.{direction}.sql")
    return path.read_text()


def _run_sql(engine, direction):
    ordinals = ORDINALS if direction == "up" else ORDINALS[::-1]
    with engine.begin() as conn:
        for ordinal in ordinals:
            conn.exec_driver_sql(_sql(ordinal, direction).replace("%", "%%"))


def _schema(engine, name):
    """Columns, indexes and constraints of the tables of T1. Server defaults are left out:
    the models use Python defaults, as the other tables of the repo do."""
    out = set()
    with engine.connect() as conn:
        for table in list(COLUMNS) + list(NEW_COLUMNS):
            args = {"s": name, "t": table}
            for row in conn.execute(text(
                    "SELECT column_name, udt_name, character_maximum_length, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema = :s AND table_name = :t"), args):
                if table in COLUMNS or row[0] in NEW_COLUMNS[table]:
                    out.add((table, "column") + tuple(str(v) for v in row))
            if table not in COLUMNS:
                continue
            for (ddl,) in conn.execute(text(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE schemaname = :s AND tablename = :t"), args):
                out.add((table, "index", ddl.replace(f"{name}.", "")))
            for (ddl,) in conn.execute(text(
                    "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                    "JOIN pg_class r ON r.oid = c.conrelid "
                    "JOIN pg_namespace n ON n.oid = r.relnamespace "
                    "WHERE n.nspname = :s AND r.relname = :t AND c.contype IN ('f', 'p', 'u')"), args):
                out.add((table, "constraint", ddl.replace(f"{name}.", "")))
    return out


@pytest.fixture
def pg_schema():
    """Factory: an engine on a new, empty schema of the temporary database."""
    if not PG_URL:
        pytest.skip("TEST_PG_URL is not set")
    if not list(MIGRATIONS.glob("01_*.up.sql")):
        pytest.skip(f"the staged SQL is not in {MIGRATIONS}")
    admin = create_engine(PG_URL)
    made = []

    def make(name):
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {name} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {name}"))
        engine = create_engine(PG_URL, connect_args={"options": f"-csearch_path={name}"})
        with engine.begin() as conn:
            conn.execute(text("CREATE SEQUENCE jobs_short_id_seq"))
        made.append((name, engine))
        return engine

    yield make
    for name, engine in made:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {name} CASCADE"))
    admin.dispose()


def _orm_schema(engine):
    from backend.models.db import Base
    Base.metadata.create_all(engine)


def _schema_before_the_feature(engine):
    from backend.models.db import Base
    Base.metadata.create_all(engine, tables=[t for t in Base.metadata.sorted_tables
                                             if t.name not in COLUMNS])
    with engine.begin() as conn:
        for table, names in NEW_COLUMNS.items():
            for name in names:
                conn.execute(text(f"ALTER TABLE {table} DROP COLUMN IF EXISTS {name}"))


def test_pg_orm_schema_equals_the_up_sql(pg_schema):
    orm, sql = pg_schema("jn_orm"), pg_schema("jn_sql")
    _orm_schema(orm)
    _schema_before_the_feature(sql)
    _run_sql(sql, "up")

    got, want = _schema(orm, "jn_orm"), _schema(sql, "jn_sql")

    assert got == want, (f"missing from the ORM: {sorted(want - got)}\n"
                         f"only in the ORM: {sorted(got - want)}")


def test_pg_down_sql_returns_the_first_schema(pg_schema):
    """Rollback of the schema that the ORM builds, then the .up.sql again."""
    before, orm = pg_schema("jn_before"), pg_schema("jn_orm")
    _schema_before_the_feature(before)
    _orm_schema(orm)
    built = _schema(orm, "jn_orm")
    assert {row[0] for row in built} >= set(COLUMNS), "the ORM does not build the new tables"

    _run_sql(orm, "down")
    assert _schema(orm, "jn_orm") == _schema(before, "jn_before")

    _run_sql(orm, "up")
    assert _schema(orm, "jn_orm") == built


def test_pg_run_migrations_upgrades_an_existing_database(pg_schema):
    from backend import seed
    old, sql = pg_schema("jn_old"), pg_schema("jn_sql")
    _schema_before_the_feature(old)
    _schema_before_the_feature(sql)
    _run_sql(sql, "up")
    db = sessionmaker(bind=old)()
    try:
        with unscoped():
            seed.run_migrations(db)
            seed.run_migrations(db)
    finally:
        db.close()

    def new_columns(engine, name):
        return {r for r in _schema(engine, name) if r[0] in NEW_COLUMNS}

    assert new_columns(old, "jn_old") == new_columns(sql, "jn_sql")


def test_pg_copy_of_us_answers_equals_sql_13(pg_schema):
    from backend.models.db import Account, Persona
    orm, sql = pg_schema("jn_orm"), pg_schema("jn_sql")
    _orm_schema(orm)
    _schema_before_the_feature(sql)
    _run_sql(sql, "up")
    ids = [uuid.uuid4() for _ in range(3)]
    changed = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    auths = [US_AUTH, {"authorized_us": "true", "work_auth_type": "",
                       "requires_sponsorship_now": None}, {}]

    def copy_in(engine, run):
        db = sessionmaker(bind=engine)()
        try:
            with unscoped():
                for i, (account_id, auth) in enumerate(zip(ids, auths)):
                    db.add(Account(id=account_id, name=f"A{i}", role="member"))
                    db.flush()
                    db.add(Persona(id=i + 1, account_id=account_id, work_auth=auth,
                                   updated_at=changed))
                db.commit()
                run(db)
                db.commit()
            answers = {tuple(str(v) for v in r) for r in db.execute(text(
                "SELECT account_id, kind, country, value, origin, confirmed_at "
                "FROM verified_answers"))}
            guarded = {str(r[0]) for r in db.execute(text(
                "SELECT account_id FROM apply_settings WHERE persona_copied_at IS NOT NULL"))}
            return answers, guarded
        finally:
            db.close()

    got = copy_in(orm, _migrate_us_answers)
    want = copy_in(sql, lambda db: db.connection().exec_driver_sql(_sql("13", "up")))

    assert got == want
    assert len(got[0]) == 5 and len(got[1]) == 3
