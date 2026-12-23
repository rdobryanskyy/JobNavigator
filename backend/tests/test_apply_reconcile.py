"""T26: the daily reconcile of the records of the Submissions (spec §6, data-model.md).

The contract of the job is in `apply_scheduler_harness.py`.
"""
import contextlib
import importlib
import logging

import pytest

from backend.accounts import context as mt
from backend.apply import snapshots
from backend.tests.apply_fixtures import make_submission
from backend.tests.apply_preparation_harness import models
from backend.tests.apply_scheduler_harness import (
    FINISHED,
    accounts,
    assert_neutral,
    clear_running,
    job,
    runs,
    state,
    submission,
)

RECONCILE = "run_apply_reconcile"
_clear = pytest.fixture(autouse=True)(clear_running)


# ── Daily reconcile ──────────────────────────────────────────────────────────

def _copy_of(db, row):
    return db.get(models().PackageSnapshot, row.snapshot_id)


def _damage(db, row, kind):
    """The record of a finished Submission is not complete or not correct."""
    if kind == "no_copy":
        row.snapshot_id = None
    elif kind == "changed_content":
        _copy_of(db, row).answers = [{"question_id": "salary", "value": "1"}]
    else:   # the approved hash is not the hash of the copy
        row.snapshot_sha256 = "0" * 64
    db.commit()


async def _one_run(db):
    await job(RECONCILE)
    rows = [row for found in runs(db, "apply_reconcile").values() for row in found]
    assert len(rows) == 1
    assert rows[0].trigger == "scheduler" and rows[0].finished_at is not None
    assert_neutral(rows[0].result_summary, rows[0].error)
    return rows[0]


async def test_complete_records_give_a_completed_run(test_db):
    for status in FINISHED:
        submission(test_db, status)
    submission(test_db, "queued")

    run = await _one_run(test_db)

    assert run.status == "completed" and run.result_summary


@pytest.mark.parametrize("status", FINISHED)
async def test_a_finished_submission_without_a_copy_is_an_error(test_db, status):
    submission(test_db, status, copy=False)

    assert (await _one_run(test_db)).status == "failed"


@pytest.mark.parametrize("kind", ["changed_content", "other_hash"])
async def test_a_copy_with_a_wrong_hash_is_an_error(test_db, kind):
    _damage(test_db, submission(test_db, "confirmed"), kind)

    assert (await _one_run(test_db)).status == "failed"


async def test_the_run_counts_the_errors_and_changes_no_row(test_db, caplog):
    caplog.set_level(logging.INFO, logger="jobnavigator")
    submission(test_db, "confirmed")
    for kind in ("no_copy", "no_copy", "changed_content"):
        _damage(test_db, submission(test_db, "confirmed"), kind)
    before = state(test_db)

    run = await _one_run(test_db)

    assert run.status == "failed" and "3" in (run.result_summary or "")
    assert state(test_db) == before
    assert_neutral(*(r.getMessage() for r in caplog.records
                     if r.name.startswith("jobnavigator")))


async def test_copies_that_the_job_seeker_deleted_are_no_error(test_db):
    row = submission(test_db, "confirmed")
    snapshots.delete_copies(test_db, row.package_id)
    test_db.expire_all()
    assert row.snapshot_id is None

    assert (await _one_run(test_db)).status == "completed"


async def test_a_later_submission_after_a_deletion_must_have_its_copy(test_db):
    """The deletion of the old copies does not excuse the record of a new Submission."""
    old = submission(test_db, "handoff")
    snapshots.delete_copies(test_db, old.package_id)
    package = test_db.get(models().ApplicationPackage, old.package_id)
    make_submission(test_db, package, None, mode="approval", status="confirmed", attempt=2,
                    snapshot_sha256="0" * 64, finished_at=models().utcnow())

    run = await _one_run(test_db)

    assert run.status == "failed" and "1 with an error" in run.result_summary


async def test_each_account_has_its_own_reconcile_run(test_db):
    owner, member = accounts(test_db)
    submission(test_db, "confirmed")
    with mt.use_account(member):
        submission(test_db, "confirmed", copy=False)

    await job(RECONCILE)

    found = runs(test_db, "apply_reconcile")
    # The owner's JobRun rows have the id of the owner
    assert [r.status for r in found[owner]] == ["completed"]
    assert [r.status for r in found[member]] == ["failed"]


async def test_an_error_in_one_account_does_not_stop_the_reconcile(test_db, monkeypatch):
    owner, member = accounts(test_db)
    broken = submission(test_db, "confirmed").package_id
    with mt.use_account(member):
        submission(test_db, "confirmed")
    real = snapshots.verify_snapshot

    def verify(snapshot):
        if snapshot.package_id == broken:
            raise RuntimeError("invented defect")
        return real(snapshot)

    monkeypatch.setattr(snapshots, "verify_snapshot", verify)
    with contextlib.suppress(ModuleNotFoundError):
        reconcile = importlib.import_module("backend.apply.reconcile")
        if hasattr(reconcile, "verify_snapshot"):
            monkeypatch.setattr(reconcile, "verify_snapshot", verify)

    with contextlib.suppress(RuntimeError):   # APScheduler logs it
        await job(RECONCILE)

    found = runs(test_db, "apply_reconcile")
    assert [r.status for r in found[owner]] == ["failed"]
    assert [r.status for r in found[member]] == ["completed"]
