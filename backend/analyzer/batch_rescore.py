"""Arithmetic batch re-score of new/saved jobs against active signals.

No LLM calls are made. Each job's LLM score stays unchanged; only
`signal_penalty` is recalculated. The feed then sorts by
`best_cv_score - signal_penalty`.

Design decisions:
- Processes only jobs with status 'new' or 'saved' (spec AC-08).
- Early exit when there are no active signals (avoids a full table scan).
- Processes at most `job_limit` jobs per run to bound run time (spec AC-13).
- Penalty computation runs in memory; a single bulk commit writes results.
- Per-job signal matching errors are isolated; DB errors abort the commit
  and are reported, so previous progress in a prior batch is kept.
"""
import uuid
import logging
from backend.analyzer.signal_domain import compute_penalty, signal_matches_job
from backend.analyzer.signal_repo import count_active_signals, get_signals_for_account
from backend.models.db import Job, JobSignal

logger = logging.getLogger("jobnavigator.batch_rescore")

# Statuses that are eligible for re-scoring.
_RESCORE_STATUSES = ("new", "saved")


def run_batch_rescore(db, *, job_limit: int = 1000) -> dict:
    """Rescore new/saved jobs against all active signals.

    Fetches signals and jobs once, computes penalties in memory, then writes
    all results in a single commit. This keeps throughput above 100 jobs/sec
    even on SQLite (spec NFR).

    Args:
        db: SQLAlchemy session (must be in the correct account context).
        job_limit: Maximum number of jobs to process in one run.

    Returns:
        Dict with keys 'processed' (int), 'errors' (int), and optionally
        'skipped_no_signals' (bool).
    """
    active_count = count_active_signals(db)
    if active_count == 0:
        logger.info("batch_rescore: no active signals — skipping run")
        return {"processed": 0, "errors": 0, "skipped_no_signals": True}

    # Fetch all enabled signals once.
    signals = get_signals_for_account(db, enabled=True, limit=active_count)

    jobs = (
        db.query(Job)
        .filter(Job.status.in_(_RESCORE_STATUSES))
        .order_by(Job.discovered_at.asc())
        .limit(job_limit)
        .all()
    )

    if not jobs:
        return {"processed": 0, "errors": 0}

    # --- In-memory pass: compute penalties and collect JobSignal pairs ---
    job_ids = [j.id for j in jobs]
    penalties: dict = {}  # job.id -> int
    new_job_signals: list = []  # (job_id, signal_id) pairs to insert

    errors = 0
    for job in jobs:
        try:
            description = job.description or ""
            matched = []
            for sig in signals:
                if signal_matches_job(sig.normalized_value, description):
                    matched.append(sig)
            penalties[job.id] = compute_penalty(len(matched))
            for sig in matched:
                new_job_signals.append((job.id, sig.id))
        except Exception as exc:
            errors += 1
            logger.error("batch_rescore: in-memory error on job %s: %s", job.id, exc)

    # --- Single bulk write pass ---
    try:
        # Clear old JobSignal rows for all processed jobs in one DELETE.
        db.query(JobSignal).filter(JobSignal.job_id.in_(job_ids)).delete(
            synchronize_session=False
        )

        # Insert new JobSignal rows in bulk.
        if new_job_signals:
            db.bulk_insert_mappings(
                JobSignal,
                [
                    {"id": uuid.uuid4(), "job_id": jid, "signal_id": sid}
                    for jid, sid in new_job_signals
                ],
            )

        # Update signal_penalty on each job object (already in the session).
        for job in jobs:
            if job.id in penalties:
                job.signal_penalty = penalties[job.id]

        db.commit()
        processed = len(penalties)
    except Exception as exc:
        db.rollback()
        errors += len(jobs)
        processed = 0
        logger.error("batch_rescore: bulk write failed: %s", exc)

    logger.info("batch_rescore: processed=%d errors=%d", processed, errors)
    return {"processed": processed, "errors": errors}
