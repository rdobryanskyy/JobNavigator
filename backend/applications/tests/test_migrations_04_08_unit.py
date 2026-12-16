"""Unit tests for Alembic migration files 04-08.

Verify importability, revision chaining, and ScriptDirectory discovery.
No live database required.

AC-02, AC-03, AC-05, AC-06, AC-14.
"""
import importlib
import sys


def _load(module_path: str):
    if module_path in sys.modules:
        return sys.modules[module_path]
    return importlib.import_module(module_path)


def test_migration_04_importable():
    m = _load("backend.alembic.versions.20261216_120300_create_search_profiles")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120200"


def test_migration_05_importable():
    m = _load("backend.alembic.versions.20261216_120400_create_master_cvs")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120300"


def test_migration_06_importable():
    m = _load("backend.alembic.versions.20261216_120500_create_applications")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120400"


def test_migration_07_importable():
    m = _load("backend.alembic.versions.20261216_120600_create_tailored_cvs")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120500"


def test_migration_08_importable():
    m = _load("backend.alembic.versions.20261216_120700_create_cover_letters")
    assert callable(m.upgrade)
    assert callable(m.downgrade)
    assert m.down_revision == "20261216_120600"


def test_alembic_script_directory_sees_all_eight_revisions():
    """ScriptDirectory must find all 8 revisions."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config("backend/alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    rev_ids = {r.revision for r in script.walk_revisions()}
    expected = {
        "20261216_120000",
        "20261216_120100",
        "20261216_120200",
        "20261216_120300",
        "20261216_120400",
        "20261216_120500",
        "20261216_120600",
        "20261216_120700",
    }
    assert expected <= rev_ids, f"Missing revisions: {expected - rev_ids}"
