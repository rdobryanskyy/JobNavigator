"""Shared parts of the T29 route tests: a Submission in each state and the reply shapes."""
from datetime import datetime, timedelta

from backend.models.db import (
    Application, ApplicationPackage, ApplySettings, ApplyWorkerState, Submission, utcnow,
)
from backend.tests import apply_fixtures as fx
from backend.tests.apply_routes_harness import NOBODY, error, ok

SUBS = "/api/apply/submissions"
SENDING, UNATTENDED = "/api/apply/sending", "/api/apply/unattended"
MISSING = "apply.submission_not_found"
SUMMARY = {"id", "package_id", "company", "title", "mode", "status", "attempt", "reason_code",
           "approved_at", "approval_expires_at", "created_at", "started_at", "clicked_at",
           "finished_at", "resolved_at", "marked_error_at"}
SENDING_FIELDS = {"stopped_at", "unattended_enabled", "queued_count", "running",
                  "worker_last_seen_at", "next_submission_not_before"}
UNATTENDED_FIELDS = {"enabled_at", "off_reason", "min_score", "daily_limit", "used_today",
                     "allowed_ats", "supported_ats", "trial_run"}
COMPANY, TITLE, ANSWER = "Zebulon Secret GmbH", "Hidden Gardener", "SECRET-ANSWER"
_PACKAGE_STATUS = {"queued": "approved", "running": "approved", "clicking": "approved",
                   "confirmed": "submitted", "unconfirmed": "unconfirmed", "failed": "handoff",
                   "handoff": "handoff", "cancelled": "ready"}
_REASONS = {"failed": "technical_failure", "handoff": "captcha_required",
            "cancelled": "removed_from_queue"}
QUESTION = {"question_id": "q1", "text": "Do you have a work permit?", "required": True,
            "options": ["Yes", "No"], "kind": "work_permit", "country": "DE", "value": ANSWER,
            "source": "verified_answer", "verified_answer_id": NOBODY}
CONSENT = {"consent_id": "c1", "text": "Test consent", "required": True, "accepted": True}
FACT = {"fact_id": "f1", "text": "Test fact", "document": "cv", "source": "master_cv",
        "source_ref": "work[0].highlights[1]"}


def make(db, status="queued", mode="approval", package_values=None, snapshot_values=None, **kw):
    """A Submission in `status` with its vacancy, package and copy."""
    now = utcnow()
    job = fx.make_job(db, company=COMPANY, title=TITLE)
    sent = status == "confirmed"
    package = fx.make_package(db, job, **{
        "company": COMPANY, "company_key": "zebulon secret", "title": TITLE, "origin": "manual",
        "status": _PACKAGE_STATUS[status], "submitted_at": now if sent else None,
        **(package_values or {})})
    snapshot = fx.make_snapshot(db, package, **{
        "answers": [QUESTION], "consents": [CONSENT], "facts": [FACT],
        **(snapshot_values or {})})
    started = None if status in ("queued", "cancelled") else now - timedelta(minutes=5)
    values = dict(
        mode=mode, status=status, approved_at=now if mode == "approval" else None,
        attempt=0 if started is None else 1, started_at=started,
        clicked_at=started if status in ("clicking", "unconfirmed", "confirmed") else None,
        finished_at=now if status in ("confirmed", "unconfirmed", "failed", "handoff") else None,
        reason_code=_REASONS.get(status))
    return fx.make_submission(db, package, snapshot, **{**values, **kw})


def mode_on(db, **kw):
    return fx.make_apply_settings(db, **{
        "unattended_enabled_at": utcnow() - timedelta(days=1), "allowed_ats": ["greenhouse"],
        **kw})


def settings(db):
    db.expire_all()
    return db.query(ApplySettings).first()


def settings_values(db):
    """A copy of the values: the row itself changes with the next read."""
    row = settings(db)
    return row and {c.key: getattr(row, c.key) for c in ApplySettings.__table__.columns}


def row_of(db, model, row_id):
    db.expire_all()
    return db.get(model, row_id)


def states(db, submission):
    """(status of the Submission, status of its package)."""
    sent = row_of(db, Submission, submission.id)
    return sent.status, db.get(ApplicationPackage, sent.package_id).status


def everything(db):
    """Each value that a sending route can change."""
    db.expire_all()
    submissions = sorted((str(s.id), s.status, s.reason_code, str(s.resolved_at),
                          str(s.marked_error_at)) for s in db.query(Submission).all())
    packages = sorted((str(p.id), p.status) for p in db.query(ApplicationPackage).all())
    return settings_values(db), submissions, packages, db.query(Application).count()


def worker(db, **kw):
    db.add(ApplyWorkerState(id=1, **kw))
    db.commit()


def moment(text):
    value = datetime.fromisoformat(text)
    assert value.utcoffset() is not None, f"a time without a zone: {text}"
    return value


def summary(response, status=200):
    body = ok(response, status)
    assert set(body) == SUMMARY, sorted(set(body) ^ SUMMARY)
    return body


def missing(response):
    error(response, 404, MISSING)
    assert COMPANY not in response.text and TITLE not in response.text
