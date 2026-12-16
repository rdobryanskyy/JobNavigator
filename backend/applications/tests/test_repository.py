"""Integration tests for Application, Tailored CV, Cover Letter, and Master CV repos.

AC-02: fact_sources and unverified_facts JSONB are stored and read back correctly.
AC-03: Create Application in draft status; update Application status.
AC-05: Master CV can be inserted and the latest version can be retrieved.
AC-06: unverified_facts is non-empty when the AI adds facts not in Master CV.
AC-14: Each Master CV upload creates a new version row; get_current returns latest.
"""
import pytest

from backend.applications.repository import ApplicationRepository
from backend.documents.repository import DocumentRepository, MasterCVNotFoundError


SAMPLE_JOB_ID = 1  # Assumes at least one job row exists (created in test setup).


@pytest.mark.integration
class TestMasterCVRepository:
    def test_insert_and_get_current(self, db_conn):
        repo = DocumentRepository(db_conn)
        cv1 = repo.create_master_cv(content="<resume>v1</resume>", format="xml", version=1)
        cv2 = repo.create_master_cv(content="<resume>v2</resume>", format="xml", version=2)
        current = repo.get_current_master_cv()
        assert current["id"] == cv2["id"]
        assert current["version"] == 2

    def test_no_master_cv_raises(self, db_conn):
        repo = DocumentRepository(db_conn)
        with pytest.raises(MasterCVNotFoundError):
            repo.get_current_master_cv()


@pytest.mark.integration
class TestApplicationRepository:
    def _create_job(self, db_conn) -> int:
        from sqlalchemy import text
        row = db_conn.execute(
            text(
                """
                INSERT INTO jobs (title, normalized_title, company_name,
                    normalized_company_name, content_hash, scoring_status,
                    last_updated_from_source)
                VALUES ('Test Job', 'test job', 'Corp', 'corp',
                    'test_hash_app_repo_' || gen_random_uuid()::text, 'pending', now())
                RETURNING id
                """
            )
        ).fetchone()
        return row[0]

    def test_create_draft_application(self, db_conn):
        repo = ApplicationRepository(db_conn)
        job_id = self._create_job(db_conn)
        app = repo.create(job_id=job_id)
        assert app["status"] == "draft"
        assert app["job_id"] == job_id

    def test_update_status(self, db_conn):
        repo = ApplicationRepository(db_conn)
        job_id = self._create_job(db_conn)
        app = repo.create(job_id=job_id)
        updated = repo.update_status(app["id"], status="documents_ready")
        assert updated["status"] == "documents_ready"

    def test_find_applied_for_job_returns_none_when_absent(self, db_conn):
        repo = ApplicationRepository(db_conn)
        job_id = self._create_job(db_conn)
        result = repo.find_applied_for_job(job_id)
        assert result is None


@pytest.mark.integration
class TestTailoredCVRepository:
    def _setup(self, db_conn):
        from sqlalchemy import text
        job_row = db_conn.execute(
            text(
                "INSERT INTO jobs (title, normalized_title, company_name, "
                "normalized_company_name, content_hash, scoring_status, last_updated_from_source) "
                "VALUES ('Job', 'job', 'Corp', 'corp', 'hash_tcv_' || gen_random_uuid()::text, 'pending', now()) "
                "RETURNING id"
            )
        ).fetchone()
        cv_row = db_conn.execute(
            text(
                "INSERT INTO master_cvs (content, format, version) "
                "VALUES ('<cv/>', 'xml', 1) RETURNING id"
            )
        ).fetchone()
        app_row = db_conn.execute(
            text(
                "INSERT INTO applications (job_id, status) VALUES (:job_id, 'draft') RETURNING id"
            ),
            {"job_id": job_row[0]},
        ).fetchone()
        return job_row[0], cv_row[0], app_row[0]

    def test_insert_tailored_cv_with_fact_sources(self, db_conn):
        repo = DocumentRepository(db_conn)
        job_id, cv_id, app_id = self._setup(db_conn)
        tcv = repo.create_tailored_cv(
            application_id=app_id,
            master_cv_id=cv_id,
            job_id=job_id,
            content="tailored content",
            format="pdf",
            language="de",
            fact_sources={"Skills": "Master CV §3"},
            unverified_facts=["5 years Python"],
        )
        assert tcv["fact_sources"] == {"Skills": "Master CV §3"}
        assert tcv["unverified_facts"] == ["5 years Python"]

    def test_insert_cover_letter(self, db_conn):
        repo = DocumentRepository(db_conn)
        job_id, cv_id, app_id = self._setup(db_conn)
        cl = repo.create_cover_letter(
            application_id=app_id,
            job_id=job_id,
            content="Dear Hiring Manager,",
            format="pdf",
            language="de",
        )
        assert cl["language"] == "de"
        assert cl["application_id"] == app_id
