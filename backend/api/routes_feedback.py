"""REST endpoints for the job-feedback feature.

Endpoints implement the OpenAPI contract in
docs/features/job-feedback/contracts/openapi.yaml.

All endpoints require a Bearer token (enforced by the auth middleware in
main.py). Account scoping is handled by the ORM middleware automatically.
"""
import time
import logging
from collections import defaultdict
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from backend.models.db import get_db, Job, SIGNAL_CATEGORIES
from backend.api.errors import APIError
from backend.api._input import str_field
from backend.analyzer.feedback_repo import create_feedback, mark_feedback_as_note, get_feedback_for_job
from backend.analyzer.signal_repo import (
    create_signal,
    find_duplicate,
    count_active_signals,
    get_signals_for_account,
    update_signal,
    delete_signal,
    get_job_signals,
    get_signal,
)
from backend.analyzer.signal_domain import assert_active_limit
from backend.analyzer.signal_extractor import extract_signals
from backend.analyzer.batch_rescore import run_batch_rescore

logger = logging.getLogger("jobnavigator.routes_feedback")

router = APIRouter(tags=["feedback", "signals"])

# ---------------------------------------------------------------------------
# Rate limiting: 10 feedback submissions per minute per account.
# ---------------------------------------------------------------------------
_RATE_LIMIT = 10
_RATE_WINDOW = 60  # seconds

# {account_id: (window_start, count)}
_rate_counters: dict = defaultdict(lambda: (0.0, 0))


def _reset_rate_limit_counters() -> None:
    """Reset all rate limit counters. Used in tests."""
    _rate_counters.clear()


def _is_rate_limited(account_id) -> bool:
    """Return True when the account has exceeded the rate limit."""
    now = time.monotonic()
    start, count = _rate_counters[account_id]
    if now - start > _RATE_WINDOW:
        _rate_counters[account_id] = (now, 1)
        return False
    if count >= _RATE_LIMIT:
        return True
    _rate_counters[account_id] = (start, count + 1)
    return False


def _current_account_id(db: Session):
    """The account_id of the current request context."""
    from backend.accounts.context import current_account
    return current_account.get()


# ---------------------------------------------------------------------------
# Helpers — serialize ORM objects to dict
# ---------------------------------------------------------------------------

def _feedback_dict(fb) -> dict:
    return {
        "id": str(fb.id),
        "account_id": str(fb.account_id) if fb.account_id else None,
        "job_id": str(fb.job_id),
        "text": fb.text,
        "note_only": fb.note_only,
        "created_at": fb.created_at.isoformat() if fb.created_at else None,
    }


def _signal_dict(sig) -> dict:
    return {
        "id": str(sig.id),
        "account_id": str(sig.account_id) if sig.account_id else None,
        "category": sig.category,
        "normalized_value": sig.normalized_value,
        "source_feedback_id": str(sig.source_feedback_id) if sig.source_feedback_id else None,
        "enabled": sig.enabled,
        "created_at": sig.created_at.isoformat() if sig.created_at else None,
        "updated_at": sig.updated_at.isoformat() if sig.updated_at else None,
    }


# ---------------------------------------------------------------------------
# POST /api/jobs/{job_id}/feedback — submit feedback and extract signals
# ---------------------------------------------------------------------------

@router.post("/jobs/{job_id}/feedback")
async def submit_feedback(job_id: str, body: dict, db: Session = Depends(get_db)):
    """Save feedback for a job and return in-memory extracted signals (AC-01).

    Rate limit: 10 requests per minute per account (spec §6.1).
    When the LLM returns no signals, feedback is saved as note_only=True (AC-09, AC-15).
    """
    account_id = _current_account_id(db)
    if _is_rate_limited(account_id):
        raise APIError(429, "feedback.rate_limit_exceeded",
                       "Rate limit exceeded. Try again in 60 seconds.")

    text = str_field(body, "text")

    # Validate the job exists.
    job = db.query(Job).filter_by(id=job_id).first()
    if job is None:
        raise APIError(404, "job.not_found", "Job not found.")

    # create_feedback raises ValueError when text is blank (AC-02).
    try:
        fb = create_feedback(db, job_id=job.id, text=text)
    except ValueError:
        raise APIError(400, "feedback.empty_text", "Enter feedback text.")

    # Call the Signal Extractor (may return [] on timeout or error — AC-09, AC-15).
    job_description = job.description or ""
    extracted = await extract_signals(fb.text, job_description)

    if not extracted:
        # Mark the feedback as a plain note (AC-09, AC-15).
        fb = mark_feedback_as_note(db, feedback_id=fb.id)

    return {
        "feedback": _feedback_dict(fb),
        "extracted_signals": extracted,
    }


# ---------------------------------------------------------------------------
# POST /api/signals — confirm and persist extracted signals
# ---------------------------------------------------------------------------

@router.post("/signals")
def confirm_signals(body: dict, db: Session = Depends(get_db)):
    """Save confirmed signals to the Signal Store.

    Signals that duplicate an existing (category, normalized_value) are skipped
    and reported in skipped_duplicates (AC-07). Returns 422 when the account
    already has 100 active signals (spec §6.1).
    """
    signals_in = body.get("signals", [])
    source_feedback_id = body.get("source_feedback_id")
    # job_id is accepted for future use but not required for saving signals.

    # Check active signal limit before saving (spec §6.1).
    active = count_active_signals(db)
    try:
        assert_active_limit(active)
    except ValueError as exc:
        raise APIError(422, "signal.limit_exceeded", str(exc))

    saved = []
    skipped = []

    for item in signals_in:
        cat = item.get("category", "")
        val = (item.get("normalized_value") or "").strip()
        if not cat or not val:
            continue
        if cat not in SIGNAL_CATEGORIES:
            raise APIError(400, "signal.invalid_category",
                           f"Invalid category: {cat!r}. Valid values: {', '.join(SIGNAL_CATEGORIES)}.")

        existing = find_duplicate(db, category=cat, normalized_value=val)
        if existing is not None:
            skipped.append({"category": cat, "normalized_value": val})
            continue

        sig = create_signal(
            db,
            category=cat,
            normalized_value=val,
            source_feedback_id=source_feedback_id,
        )
        saved.append(_signal_dict(sig))

    return {"saved": saved, "skipped_duplicates": skipped}


# ---------------------------------------------------------------------------
# GET /api/signals — list signals with cursor pagination
# ---------------------------------------------------------------------------

@router.get("/signals")
def list_signals(
    after: Optional[str] = None,
    before: Optional[str] = None,
    limit: int = 20,
    enabled: Optional[bool] = None,
    db: Session = Depends(get_db),
):
    """Return signals for the account with cursor pagination (US-03)."""
    limit = max(1, min(limit, 100))
    items = get_signals_for_account(db, enabled=enabled, after=after, before=before,
                                    limit=limit + 1)
    has_next = len(items) > limit
    if has_next:
        items = items[:limit]

    next_cursor = str(items[-1].id) if has_next and items else None

    return {
        "items": [_signal_dict(s) for s in items],
        "has_next": has_next,
        "has_prev": after is not None,
        "next_cursor": next_cursor,
    }


# ---------------------------------------------------------------------------
# POST /api/signals/rescore — trigger Batch Re-score (must come before /{signal_id})
# ---------------------------------------------------------------------------

@router.post("/signals/rescore")
def trigger_rescore(db: Session = Depends(get_db)):
    """Run arithmetic Batch Re-score for all new/saved jobs (AC-08, AC-13)."""
    # Count eligible jobs to calculate remaining after the run.
    from backend.models.db import Job as _Job
    total = db.query(_Job).filter(_Job.status.in_(("new", "saved"))).count()

    result = run_batch_rescore(db, job_limit=1000)
    processed = result["processed"]
    errors = result.get("errors", 0)

    remaining = max(0, total - processed)
    is_partial = processed < total or errors > 0
    status = "partial" if is_partial else "complete"
    error_msg = f"Job limit reached (1000). Run re-score again to continue." if is_partial else None

    body = {
        "status": status,
        "processed": processed,
        "remaining": remaining,
        "error": error_msg,
    }
    if is_partial:
        return JSONResponse(status_code=207, content=body)
    return body


# ---------------------------------------------------------------------------
# PATCH /api/signals/{signal_id} — update a signal
# ---------------------------------------------------------------------------

@router.patch("/signals/{signal_id}")
def patch_signal(signal_id: str, body: dict, db: Session = Depends(get_db)):
    """Update category, normalized_value, or enabled on a signal (AC-05, AC-12)."""
    sig = get_signal(db, signal_id=signal_id)
    if sig is None:
        raise APIError(404, "signal.not_found", "Signal not found.")

    allowed = {k: v for k, v in body.items() if k in ("category", "normalized_value", "enabled")}
    if "category" in allowed and allowed["category"] not in SIGNAL_CATEGORIES:
        raise APIError(400, "signal.invalid_category",
                       f"Invalid category: {allowed['category']!r}. Valid values: {', '.join(SIGNAL_CATEGORIES)}.")
    try:
        updated = update_signal(db, signal_id=sig.id, **allowed)
    except ValueError as exc:
        raise APIError(404, "signal.not_found", str(exc))

    return _signal_dict(updated)


# ---------------------------------------------------------------------------
# DELETE /api/signals/{signal_id} — delete a signal
# ---------------------------------------------------------------------------

@router.delete("/signals/{signal_id}", status_code=204)
def delete_signal_route(signal_id: str, db: Session = Depends(get_db)):
    """Remove a signal from the Signal Store (AC-04)."""
    sig = get_signal(db, signal_id=signal_id)
    if sig is None:
        raise APIError(404, "signal.not_found", "Signal not found.")

    try:
        delete_signal(db, signal_id=sig.id)
    except ValueError as exc:
        raise APIError(404, "signal.not_found", str(exc))


# ---------------------------------------------------------------------------
# GET /api/jobs/{job_id}/signals — get triggered signals for a job card badge
# ---------------------------------------------------------------------------

@router.get("/jobs/{job_id}/signals")
def get_job_triggered_signals(job_id: str, db: Session = Depends(get_db)):
    """Return signals that fired against this job in the last Batch Re-score (AC-10)."""
    job = db.query(Job).filter_by(id=job_id).first()
    if job is None:
        raise APIError(404, "job.not_found", "Job not found.")

    triggered = get_job_signals(db, job_id=job.id)
    return {
        "items": [
            {
                "signal_id": str(item["signal_id"]),
                "category": item["category"],
                "normalized_value": item["normalized_value"],
            }
            for item in triggered
        ]
    }
