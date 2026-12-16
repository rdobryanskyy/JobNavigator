"""Shared test fixtures for JobNavigator DE.

Integration fixtures connect to a real PostgreSQL instance.
They are marked with pytest.mark.integration and skip automatically
when the database is not reachable.
"""
import os
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://jobnavigator:password@localhost:5432/jobnavigator",
)


def _db_reachable(url: str) -> bool:
    try:
        engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def db_engine():
    """Return an SQLAlchemy engine connected to the test database.

    Skip the test if the database is not reachable.
    """
    if not _db_reachable(TEST_DB_URL):
        pytest.skip("PostgreSQL not reachable — integration test skipped (require_integration: auto)")
    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def db_conn(db_engine):
    """Return a transactional DB connection; roll back after each test."""
    with db_engine.connect() as conn:
        trans = conn.begin()
        yield conn
        trans.rollback()
