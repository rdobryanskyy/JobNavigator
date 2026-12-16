"""Unit tests for Alembic migration files 01-03.

These tests do NOT require a live database. They verify that:
- Each migration module can be imported.
- Each module exposes upgrade() and downgrade() callables.
- Revision chaining is correct (down_revision links form a chain).

AC-04, AC-09, AC-12, AC-13.
"""
import importlib
import sys


def _load(module_path: str):
    """Import a module by dotted path and return it."""
    if module_path in sys.modules:
        return sys.modules[module_path]
    return importlib.import_module(module_path)


def test_migration_01_importable():
    m = _load("backend.alembic.versions.20261216_120000_create_job_sources")
    assert callable(m.upgrade), "upgrade must be callable"
    assert callable(m.downgrade), "downgrade must be callable"
    assert m.down_revision is None, "first migration has no predecessor"


def test_migration_02_importable():
    m = _load("backend.alembic.versions.20261216_120100_create_jobs")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120000", "02 must follow 01"


def test_migration_03_importable():
    m = _load("backend.alembic.versions.20261216_120200_create_job_source_jobs")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120100", "03 must follow 02"


def test_alembic_script_directory_sees_three_revisions():
    """Alembic ScriptDirectory reads all three revisions from alembic.ini."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config("backend/alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    revisions = list(script.walk_revisions())
    rev_ids = {r.revision for r in revisions}
    assert "20261216_120000" in rev_ids, "Migration 01 must be found"
    assert "20261216_120100" in rev_ids, "Migration 02 must be found"
    assert "20261216_120200" in rev_ids, "Migration 03 must be found"
