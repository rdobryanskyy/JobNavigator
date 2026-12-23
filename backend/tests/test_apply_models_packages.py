"""automatic-application T2: Application packages, copies, Submissions and role confirmations.

The PostgreSQL tests run only when TEST_PG_URL names a temporary PostgreSQL 16 (see
test_apply_models_settings.py).
"""
import io
import json
import zipfile

import pytest
from sqlalchemy import event, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.accounts.context import unscoped, use_account
from backend.tests.apply_fixtures import (LETTER_PDF, PDF, make_job, make_package,
                                          make_snapshot, make_submission)
from backend.tests.test_apply_models_settings import PG_URL, _sql, pg_schema  # noqa: F401 (fixture)

MODELS = ("ApplicationPackage", "PackageSnapshot", "Submission", "RoleConfirmation")
COLUMNS = {
    "application_packages": {
        "id", "account_id", "job_id", "company_id", "resume_id", "cover_letter_id",
        "application_id", "company", "company_key", "title", "origin", "status", "reason_code",
        "reason_detail", "form_url", "form_source", "ats", "form_read_status",
        "form_read_attempts", "form_requested_at", "form_structure", "answers", "consents",
        "facts", "open_items", "submitted_at", "submitted_via", "copies_purged_at",
        "created_at", "updated_at"},
    "package_snapshots": {
        "id", "account_id", "package_id", "version", "sha256", "cv_pdf", "cover_letter_pdf",
        "answers", "consents", "facts", "job_text", "form_text", "form_url", "created_at"},
    "submissions": {
        "id", "account_id", "package_id", "snapshot_id", "snapshot_sha256", "mode",
        "approved_at", "status", "attempt", "reason_code", "reason_detail",
        "confirmation_text", "created_at", "started_at", "clicked_at", "finished_at",
        "resolved_at", "marked_error_at"},
    "role_confirmations": {
        "id", "account_id", "package_id", "previous_package_id", "previous_application_id",
        "created_at"},
}
# data-model.md, Indexes. A unique constraint counts as an index.
INDEXES = {
    "application_packages": {
        "uq_application_packages_job", "ix_application_packages_account_id",
        "ix_application_packages_acct_status_updated", "ix_application_packages_acct_company",
        "ix_application_packages_form_queue", "ix_application_packages_company_id",
        "ix_application_packages_resume_id", "ix_application_packages_cover_letter_id",
        "ix_application_packages_application_id"},
    "package_snapshots": {"uq_package_snapshots_package_version",
                          "ix_package_snapshots_account_id"},
    "submissions": {
        "uq_submissions_package_live", "ix_submissions_account_id", "ix_submissions_open",
        "ix_submissions_acct_mode_started", "ix_submissions_package_id",
        "ix_submissions_snapshot_id"},
    "role_confirmations": {
        "uq_role_confirmations_package", "uq_role_confirmations_application",
        "ix_role_confirmations_account_id", "ix_role_confirmations_previous_package_id",
        "ix_role_confirmations_previous_application_id"},
}
LIVE = ("queued", "running", "clicking", "unconfirmed", "confirmed")
FINISHED_WITHOUT_SEND = ("failed", "cancelled", "handoff")


def _model(name):
    from backend.models import db as m
    model = getattr(m, name, None)
    assert model is not None, f"backend.models.db has no model {name}"
    return model


@pytest.fixture(params=["sqlite", "postgresql"])
def db(request):
    """A session of the owner account on SQLite, then on PostgreSQL 16."""
    if request.param == "sqlite":
        yield request.getfixturevalue("test_db")
        return
    from backend.models.db import Account, Base
    engine = request.getfixturevalue("pg_schema")("jn_orm")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    with unscoped():
        owner = Account(name="Test User", role="owner")
        session.add(owner)
        session.commit()
        owner_id = owner.id
    with use_account(owner_id):
        yield session
    session.close()   # open locks would block the schema drop


def _rejected(db, make):
    with pytest.raises(IntegrityError):
        make()
    db.rollback()


def _package(db, **kw):
    return make_package(db, make_job(db), **kw)


def _tracker_row(db, job):
    from backend.models.db import Application
    row = Application(job_id=job.id)
    db.add(row)
    db.commit()
    return row


# ── Tables, indexes, defaults ────────────────────────────────────────────────

@pytest.mark.parametrize("table", sorted(COLUMNS))
def test_create_all_builds_the_table_and_its_indexes(test_db, table):
    insp = inspect(test_db.get_bind())
    assert table in insp.get_table_names()
    assert {c["name"] for c in insp.get_columns(table)} == COLUMNS[table]
    names = {i["name"] for i in insp.get_indexes(table)}
    names |= {u["name"] for u in insp.get_unique_constraints(table)}
    assert names >= INDEXES[table], f"missing: {sorted(INDEXES[table] - names)}"


@pytest.mark.parametrize("name", MODELS)
def test_each_new_model_belongs_to_an_account(name):
    from backend.models.db import AccountScoped
    assert issubclass(_model(name), AccountScoped)


def test_a_new_package_and_submission_start_empty(test_db):
    Package, Sub = _model("ApplicationPackage"), _model("Submission")
    package = Package(title="Backend Developer", origin="manual")
    test_db.add(package)
    test_db.commit()
    sub = Sub(package_id=package.id, mode="approval")
    test_db.add(sub)
    test_db.commit()
    test_db.refresh(package)
    test_db.refresh(sub)
    assert (package.status, package.form_read_attempts) == ("preparing", 0)
    assert (package.answers, package.consents, package.facts, package.open_items) == ([], [], [], [])
    assert (sub.status, sub.attempt, sub.approved_at, sub.clicked_at) == ("queued", 0, None, None)
    assert package.account_id is not None and sub.account_id == package.account_id


# ── One package for each job ─────────────────────────────────────────────────

def test_a_job_has_only_one_package(db):
    """AC-01: a second preparation of one job does not make a second Application."""
    _model("ApplicationPackage")
    job = make_job(db)
    job_id = job.id
    make_package(db, job)
    _rejected(db, lambda: make_package(db, job, status="preparing"))
    assert db.query(_model("ApplicationPackage")).filter_by(job_id=job_id).count() == 1
    _package(db)


def test_records_without_a_job_do_not_collide(db):
    """AC-20: the record stays after the job is gone, so job_id can be empty on many rows."""
    make_package(db, None)
    make_package(db, None)
    assert db.query(_model("ApplicationPackage")).count() == 2


# ── One live Submission for each package ─────────────────────────────────────

@pytest.mark.parametrize("status", LIVE)
def test_no_second_submission_beside_a_live_one(db, status):
    """AC-21, AC-30: the database refuses a repeat, also after an unconfirmed result."""
    _model("Submission")
    package = _package(db)
    snapshot = make_snapshot(db, package)
    make_submission(db, package, snapshot, status=status)
    _rejected(db, lambda: make_submission(db, package, snapshot))


@pytest.mark.parametrize("status", FINISHED_WITHOUT_SEND)
def test_a_new_submission_is_possible_after_an_unsent_one(db, status):
    """AC-21, AC-26: nothing went to the employer, so a new attempt can start."""
    _model("Submission")
    from backend.apply.domain.states import SUBMISSION_STATUSES
    assert set(LIVE) | set(FINISHED_WITHOUT_SEND) == set(SUBMISSION_STATUSES)
    package = _package(db)
    snapshot = make_snapshot(db, package)
    make_submission(db, package, snapshot, status=status)
    make_submission(db, package, snapshot, status=status)
    make_submission(db, package, snapshot)
    assert db.query(_model("Submission")).filter_by(package_id=package.id).count() == 3


def test_an_unconfirmed_result_that_becomes_failed_frees_the_package(db):
    """AC-21: the Job Seeker says that the employer got nothing."""
    _model("Submission")
    package = _package(db)
    snapshot = make_snapshot(db, package)
    first = make_submission(db, package, snapshot, status="unconfirmed")
    first.status, first.reason_code = "failed", "not_received"
    db.commit()
    make_submission(db, package, snapshot)


def test_each_package_has_its_own_live_submission(db):
    _model("Submission")
    for _ in range(2):
        package = _package(db)
        make_submission(db, package, make_snapshot(db, package))
    assert db.query(_model("Submission")).count() == 2


# ── Copies and role confirmations ────────────────────────────────────────────

def test_a_copy_version_is_unique_in_one_package(db):
    """AC-05: the highest version is the current copy."""
    _model("PackageSnapshot")
    package = _package(db)
    make_snapshot(db, package, version=1)
    make_snapshot(db, package, version=2)
    _rejected(db, lambda: make_snapshot(db, package, version=2))


def test_a_submission_can_stay_without_its_copy(db):
    """AC-31: the record of the result stays after the copies are deleted."""
    _model("Submission")
    sub = make_submission(db, _package(db), None, status="confirmed")
    assert sub.snapshot_id is None and sub.snapshot_sha256 is None


def test_one_role_confirmation_for_each_earlier_application(db):
    """AC-23: the earlier application is a package or an old tracker row."""
    Confirmation = _model("RoleConfirmation")
    package, earlier = _package(db), _package(db)
    row = _tracker_row(db, make_job(db))
    ids = dict(package_id=package.id)
    earlier_id, row_id = earlier.id, row.id

    def add(**kw):
        db.add(Confirmation(**ids, **kw))
        db.commit()

    add(previous_package_id=earlier_id)
    add(previous_application_id=row_id)
    _rejected(db, lambda: add(previous_package_id=earlier_id))
    _rejected(db, lambda: add(previous_application_id=row_id))


# ── A list does not read the PDF files ───────────────────────────────────────

def test_a_list_query_does_not_select_the_pdf_columns(test_db):
    Package, Snapshot = _model("ApplicationPackage"), _model("PackageSnapshot")
    for _ in range(2):
        package = _package(test_db)
        make_snapshot(test_db, package)
    test_db.expunge_all()
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    engine = test_db.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        packages = test_db.query(Package).order_by(Package.updated_at.desc()).all()
        snapshots = test_db.query(Snapshot).all()
        pairs = test_db.execute(select(Package, Snapshot).join(
            Snapshot, Snapshot.package_id == Package.id)).all()
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert len(packages) == len(snapshots) == len(pairs) == 2
    assert any("package_snapshots" in s for s in statements)
    for column in ("cv_pdf", "cover_letter_pdf"):
        assert not [s for s in statements if column in s], f"a list query selects {column}"
        assert all(column in inspect(s).unloaded for s in snapshots)
    assert (snapshots[0].cv_pdf, snapshots[0].cover_letter_pdf) == (PDF, LETTER_PDF)


# ── Accounts: removal, copy, export ──────────────────────────────────────────

@pytest.fixture
def accounts(test_db):
    from backend.models.db import Account
    owner = test_db.query(Account).filter(Account.role == "owner").one()
    member = Account(name="Partner", role="member")
    test_db.add(member)
    test_db.commit()
    return owner.id, member.id


def _one_of_each(db, account_id, marker):
    for name in MODELS:
        _model(name)
    with use_account(account_id):
        earlier = _package(db, company=f"Co {marker}", title=f"Title {marker}")
        row = _tracker_row(db, make_job(db))
        package = _package(db, company=f"Co {marker}", title=f"Title {marker}",
                           application_id=row.id)
        snapshot = make_snapshot(db, package, cv_pdf=f"%PDF {marker}".encode(),
                                 job_text=marker)
        make_submission(db, package, snapshot, confirmation_text=marker, status="confirmed")
        db.add(_model("RoleConfirmation")(package_id=package.id, previous_package_id=earlier.id))
        db.commit()
    db.expunge_all()


def _owners(db, name):
    model = _model(name)
    with unscoped():
        return [r for (r,) in db.query(model.account_id).all()]


def test_removal_of_an_account_removes_its_packages(test_db, accounts):
    """SQLite does not enforce the cascade, so _delete_plan() must name each model."""
    from backend.accounts import admin
    owner, member = accounts
    _one_of_each(test_db, owner, "own")
    _one_of_each(test_db, member, "other")

    admin.delete_account_rows(test_db, member)

    for name in MODELS:
        left = _owners(test_db, name)
        assert left and set(left) == {owner}, f"{name}: {left}"


def test_the_removal_deletes_child_rows_before_parent_rows():
    """PostgreSQL counts a cascaded row only when its own step runs first."""
    from backend.accounts import admin
    order = [model.__table__ for _, model in admin._delete_plan()]
    new = [_model(name).__table__ for name in MODELS]
    for table in new:
        assert table in order, f"_delete_plan() lacks {table.name}"
    for table in order:
        for fk in table.foreign_keys:
            parent = fk.column.table
            if parent in order and parent is not table and (table in new or parent in new):
                assert order.index(table) < order.index(parent), f"{table.name} → {parent.name}"


def test_copy_from_does_not_copy_applications(test_db, accounts):
    """An Application belongs to the person who made it."""
    from backend.accounts import admin
    owner, member = accounts
    _one_of_each(test_db, owner, "own")

    admin.copy_from(test_db, owner, member, admin.COPY_ITEMS, owner_id=owner)
    test_db.commit()

    for name in MODELS:
        assert member not in _owners(test_db, name), name


def test_the_export_has_no_row_of_another_account(test_db, accounts):
    from backend.accounts import admin
    owner, member = accounts
    _one_of_each(test_db, owner, "own-marker")
    _one_of_each(test_db, member, "other-marker")

    with admin.build_export(test_db, owner, owner) as buf:
        with zipfile.ZipFile(io.BytesIO(buf.read())) as zf:
            content = "".join(zf.read(n).decode("utf-8") for n in zf.namelist())
            for name in zf.namelist():
                json.loads(zf.read(name))

    assert "other-marker" not in content
    assert str(member) not in content


# ── PostgreSQL 16 ────────────────────────────────────────────────────────────

ORDINALS = ("06", "07", "08", "09")


def _run_sql(engine, direction):
    ordinals = ORDINALS if direction == "up" else ORDINALS[::-1]
    with engine.begin() as conn:
        for ordinal in ordinals:
            conn.exec_driver_sql(_sql(ordinal, direction).replace("%", "%%"))


def _schema(engine, name):
    """Columns, indexes and constraints of the tables of T2, without server defaults."""
    out = set()
    queries = {
        "column": "SELECT column_name, udt_name, character_maximum_length, is_nullable "
                  "FROM information_schema.columns "
                  "WHERE table_schema = :s AND table_name = :t",
        "index": "SELECT indexdef FROM pg_indexes WHERE schemaname = :s AND tablename = :t",
        "constraint": "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                      "JOIN pg_class r ON r.oid = c.conrelid "
                      "JOIN pg_namespace n ON n.oid = r.relnamespace "
                      "WHERE n.nspname = :s AND r.relname = :t AND c.contype IN ('f', 'p', 'u')",
    }
    with engine.connect() as conn:
        for table in COLUMNS:
            for kind, query in queries.items():
                for row in conn.execute(text(query), {"s": name, "t": table}):
                    out.add((table, kind) + tuple(str(v).replace(f"{name}.", "") for v in row))
    return out


def _schema_before_t2(engine):
    from backend.models.db import Base
    Base.metadata.create_all(engine, tables=[t for t in Base.metadata.sorted_tables
                                             if t.name not in COLUMNS])


def test_pg_orm_schema_equals_the_up_sql(pg_schema):
    from backend.models.db import Base
    orm, sql = pg_schema("jn_orm"), pg_schema("jn_sql")
    Base.metadata.create_all(orm)
    _schema_before_t2(sql)
    _run_sql(sql, "up")

    got, want = _schema(orm, "jn_orm"), _schema(sql, "jn_sql")

    assert got == want, (f"missing from the ORM: {sorted(want - got)}\n"
                         f"only in the ORM: {sorted(got - want)}")


def test_pg_down_sql_removes_the_tables_and_up_restores_them(pg_schema):
    """Rollback of the schema that the ORM builds, then the .up.sql again."""
    from backend.models.db import Base
    orm = pg_schema("jn_orm")
    Base.metadata.create_all(orm)
    built = _schema(orm, "jn_orm")
    assert {row[0] for row in built} == set(COLUMNS), "the ORM does not build the new tables"
    others = set(inspect(orm).get_table_names()) - set(COLUMNS)

    _run_sql(orm, "down")
    assert set(inspect(orm).get_table_names()) == others

    _run_sql(orm, "up")
    assert _schema(orm, "jn_orm") == built
