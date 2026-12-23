"""Application and Submission states, their transitions and the reason codes.

A pair of states that is not in a table is forbidden. Names follow openapi.yaml.
"""

# `approved` means that the package has a queued or running Submission
_APPLICATION_TRANSITIONS = {
    "preparing": {"paused", "needs_input", "ready", "handoff", "withdrawn"},
    "paused": {"preparing", "withdrawn"},
    "needs_input": {"preparing", "ready", "closed", "withdrawn"},
    "ready": {"preparing", "needs_input", "approved", "closed", "withdrawn"},
    "approved": {"preparing", "needs_input", "ready", "submitted", "unconfirmed", "handoff",
                 "closed", "withdrawn"},
    "submitted": set(),
    "unconfirmed": {"submitted", "ready"},
    "handoff": {"preparing", "submitted", "withdrawn"},
    "closed": set(),
    "withdrawn": {"preparing"},
}

# After the click there is no retry and no cancel
_SUBMISSION_TRANSITIONS = {
    "queued": {"running", "cancelled"},
    "running": {"clicking", "failed", "handoff", "cancelled"},
    "clicking": {"confirmed", "unconfirmed", "handoff"},
    "confirmed": set(),
    "unconfirmed": {"confirmed", "failed"},
    "failed": set(),
    "handoff": set(),
    "cancelled": set(),
}

APPLICATION_STATUSES = tuple(_APPLICATION_TRANSITIONS)
SUBMISSION_STATUSES = tuple(_SUBMISSION_TRANSITIONS)

# The contract also has `hidden`, but the database never holds it
REASON_CODES = (
    "channel_unsupported", "form_unreadable", "captcha_required", "login_required",
    "form_structure_unknown", "value_rejected", "technical_failure",
    "content_changed", "approval_expired", "vacancy_closed",
    "blocklist_match", "company_similar", "employer_unknown", "role_similar",
    "answer_not_verified", "score_below_minimum", "ats_not_allowed",
    "consent_not_allowed", "source_not_trusted", "daily_limit_reached",
    "sending_stopped", "unattended_off", "removed_from_queue", "not_received",
    "ai_unavailable", "answer_removed",
)

# A cancelled Submission with another reason returns the Application to `ready`
_AFTER_CANCEL = {
    "content_changed": "preparing",
    "vacancy_closed": "closed",
    "answer_removed": "needs_input",
}


def can_transition_application(old: str, new: str) -> bool:
    return new in _APPLICATION_TRANSITIONS.get(old, ())


def can_transition_submission(old: str, new: str) -> bool:
    return new in _SUBMISSION_TRANSITIONS.get(old, ())


def application_status_after(submission_status: str, reason_code: str | None) -> str:
    """The Application status after `submission_finished` (events.md)."""
    if submission_status == "confirmed":
        return "submitted"
    if submission_status in ("unconfirmed", "handoff"):
        return submission_status
    if submission_status == "failed":
        # `not_received`: the Job Seeker says that the employer got nothing (AC-21)
        return "ready" if reason_code == "not_received" else "handoff"
    if submission_status == "cancelled":
        return _AFTER_CANCEL.get(reason_code, "ready")
    raise ValueError(f"Submission status '{submission_status}' is not a result")
