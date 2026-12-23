"""Test data for automatic-application (data-model.md, Test fixtures).

Each helper adds and commits one row for the current account. The model imports are in the
functions, so a test without a model fails alone.
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone

PDF = b"%PDF-1.4 test cv"
LETTER_PDF = b"%PDF-1.4 test letter"


def _save(db, row):
    db.add(row)
    db.commit()
    return row


def make_job(db, **kw):
    from backend.models.db import Job
    token = uuid.uuid4().hex
    values = dict(external_id=f"ext-{token}", content_hash=f"hash-{token}", company="Example GmbH",
                  title="Backend Developer", url=f"https://jobs.example.test/{token}",
                  source="test", status="new")
    return _save(db, Job(**{**values, **kw}))


def make_package(db, job, **kw):
    """A package in status `ready` for the company `Example GmbH`."""
    from backend.models.db import ApplicationPackage
    values = dict(job_id=job.id if job else None, company="Example GmbH", company_key="example",
                  title="Backend Developer", origin="manual", status="ready")
    return _save(db, ApplicationPackage(**{**values, **kw}))


def make_snapshot(db, package, **kw):
    """A copy with a small PDF and the SHA-256 of its content.

    The canonical form of the hash is not in the design. Use the function of
    backend/apply/snapshots.py here when it exists.
    """
    from backend.models.db import PackageSnapshot
    values = dict(package_id=package.id, version=1, cv_pdf=PDF, cover_letter_pdf=LETTER_PDF,
                  answers=[], consents=[], facts=[], job_text="backend developer",
                  form_text="first name", form_url="https://jobs.example.test/apply")
    values.update(kw)
    content = {k: v.hex() if isinstance(v, bytes) else v for k, v in values.items()
               if k not in ("package_id", "version", "sha256")}
    values.setdefault("sha256", hashlib.sha256(
        json.dumps(content, sort_keys=True, default=str).encode()).hexdigest())
    return _save(db, PackageSnapshot(**values))


def make_submission(db, package, snapshot, **kw):
    """A Submission in status `queued` with an Approval."""
    from backend.models.db import Submission
    values = dict(package_id=package.id, snapshot_id=snapshot.id if snapshot else None,
                  snapshot_sha256=snapshot.sha256 if snapshot else None, mode="approval",
                  approved_at=datetime.now(timezone.utc), status="queued")
    return _save(db, Submission(**{**values, **kw}))


def make_verified_answer(db, kind="work_permit", country="DE", **kw):
    """An answer with one phrasing."""
    from backend.models.db import AnswerPhrasing, VerifiedAnswer
    answer = _save(db, VerifiedAnswer(**{"kind": kind, "country": country, "value": "yes", **kw}))
    question = f"Question {uuid.uuid4().hex}?"
    _save(db, AnswerPhrasing(verified_answer_id=answer.id, text=question,
                             text_hash=hashlib.sha256(question.encode()).hexdigest(), lang="en"))
    return answer


def make_apply_settings(db, **kw):
    """Settings with Unattended Mode off (the model default)."""
    from backend.models.db import ApplySettings
    return _save(db, ApplySettings(**kw))
