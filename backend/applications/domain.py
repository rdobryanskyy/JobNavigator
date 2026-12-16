"""Application five-state machine with transition guards.

AC-03: States — draft, documents_ready, approved, applied, withdrawn.
AC-07: Only the allowed transitions succeed; blocked transitions raise
       ApplicationTransitionError with a human-readable reason.
AC-08: Withdrawn is a terminal state. Applied duplicate guard is at the service layer.

Transition table (ADR-0008):
    draft           → documents_ready, withdrawn
    documents_ready → approved, withdrawn
    approved        → applied, withdrawn
    applied         → (terminal — no allowed transitions)
    withdrawn       → (terminal — no allowed transitions)
"""
from __future__ import annotations

from enum import Enum


class ApplicationState(str, Enum):
    """Valid lifecycle states of an application."""

    DRAFT = "draft"
    DOCUMENTS_READY = "documents_ready"
    APPROVED = "approved"
    APPLIED = "applied"
    WITHDRAWN = "withdrawn"


class ApplicationTransitionError(Exception):
    """Raised when a state machine transition is not allowed."""

    def __init__(self, from_state: ApplicationState, to_state: ApplicationState, reason: str) -> None:
        self.from_state = from_state
        self.to_state = to_state
        self.reason = reason
        super().__init__(
            f"Cannot transition from '{from_state.value}' to '{to_state.value}': {reason}"
        )


# Allowed transition table: maps each state to the set of valid next states.
_ALLOWED: dict[ApplicationState, frozenset[ApplicationState]] = {
    ApplicationState.DRAFT: frozenset({
        ApplicationState.DOCUMENTS_READY,
        ApplicationState.WITHDRAWN,
    }),
    ApplicationState.DOCUMENTS_READY: frozenset({
        ApplicationState.APPROVED,
        ApplicationState.WITHDRAWN,
    }),
    ApplicationState.APPROVED: frozenset({
        ApplicationState.APPLIED,
        ApplicationState.WITHDRAWN,
    }),
    ApplicationState.APPLIED: frozenset(),   # terminal state
    ApplicationState.WITHDRAWN: frozenset(), # terminal state
}

_TERMINAL_REASONS: dict[ApplicationState, str] = {
    ApplicationState.APPLIED: (
        "An applied application is a terminal state. "
        "It cannot be changed after submission."
    ),
    ApplicationState.WITHDRAWN: (
        "A withdrawn application is a terminal state. "
        "It cannot be re-opened or advanced."
    ),
}


def transition(
    current: ApplicationState,
    target: ApplicationState,
) -> ApplicationState:
    """Move the application from *current* to *target* state.

    Returns the new state on success. Raises ApplicationTransitionError on
    any blocked or invalid transition.
    """
    allowed = _ALLOWED[current]

    if target in allowed:
        return target

    # Build a specific reason for the error.
    if current in _TERMINAL_REASONS:
        reason = _TERMINAL_REASONS[current]
    elif target == ApplicationState.APPLIED and current != ApplicationState.APPROVED:
        reason = (
            f"An application can only be marked as applied from the 'approved' state. "
            f"Current state is '{current.value}'."
        )
    elif target == ApplicationState.APPROVED and current == ApplicationState.DRAFT:
        reason = (
            "Documents must be attached (documents_ready) before the application "
            "can be approved."
        )
    else:
        allowed_names = ", ".join(s.value for s in allowed) or "none"
        reason = (
            f"Transition to '{target.value}' is not allowed from '{current.value}'. "
            f"Allowed next states: {allowed_names}."
        )

    raise ApplicationTransitionError(current, target, reason)
