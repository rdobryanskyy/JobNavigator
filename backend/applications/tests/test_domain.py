"""Unit tests for Application five-state machine with transition guards.

AC-03: States — draft, documents_ready, approved, applied, withdrawn.
AC-07: Allowed transitions only; blocked transitions raise ApplicationTransitionError.
AC-08: Withdrawn is a terminal state; Applied is enforced at the service layer.

State machine (ADR-0008):
  draft → documents_ready → approved → applied
  draft | documents_ready | approved → withdrawn
  withdrawn → (no further transitions)
"""
import pytest

from backend.applications.domain import (
    ApplicationState,
    ApplicationTransitionError,
    transition,
)


# --- ApplicationState ---

class TestApplicationState:
    def test_all_five_states_exist(self):
        states = {s.value for s in ApplicationState}
        assert states == {"draft", "documents_ready", "approved", "applied", "withdrawn"}


# --- Allowed transitions ---

class TestAllowedTransitions:
    def test_draft_to_documents_ready(self):
        new_state = transition(ApplicationState.DRAFT, ApplicationState.DOCUMENTS_READY)
        assert new_state == ApplicationState.DOCUMENTS_READY

    def test_documents_ready_to_approved(self):
        new_state = transition(ApplicationState.DOCUMENTS_READY, ApplicationState.APPROVED)
        assert new_state == ApplicationState.APPROVED

    def test_approved_to_applied(self):
        new_state = transition(ApplicationState.APPROVED, ApplicationState.APPLIED)
        assert new_state == ApplicationState.APPLIED

    def test_draft_to_withdrawn(self):
        new_state = transition(ApplicationState.DRAFT, ApplicationState.WITHDRAWN)
        assert new_state == ApplicationState.WITHDRAWN

    def test_documents_ready_to_withdrawn(self):
        new_state = transition(ApplicationState.DOCUMENTS_READY, ApplicationState.WITHDRAWN)
        assert new_state == ApplicationState.WITHDRAWN

    def test_approved_to_withdrawn(self):
        new_state = transition(ApplicationState.APPROVED, ApplicationState.WITHDRAWN)
        assert new_state == ApplicationState.WITHDRAWN


# --- Blocked transitions ---

class TestBlockedTransitions:
    def _raises(self, from_state: ApplicationState, to_state: ApplicationState) -> None:
        with pytest.raises(ApplicationTransitionError) as exc_info:
            transition(from_state, to_state)
        assert exc_info.value.reason, "Exception must carry a reason message"

    def test_withdrawn_to_draft_is_blocked(self):
        self._raises(ApplicationState.WITHDRAWN, ApplicationState.DRAFT)

    def test_withdrawn_to_documents_ready_is_blocked(self):
        self._raises(ApplicationState.WITHDRAWN, ApplicationState.DOCUMENTS_READY)

    def test_withdrawn_to_approved_is_blocked(self):
        self._raises(ApplicationState.WITHDRAWN, ApplicationState.APPROVED)

    def test_withdrawn_to_applied_is_blocked(self):
        self._raises(ApplicationState.WITHDRAWN, ApplicationState.APPLIED)

    def test_applied_to_any_state_is_blocked(self):
        for target in ApplicationState:
            if target != ApplicationState.APPLIED:
                self._raises(ApplicationState.APPLIED, target)

    def test_draft_to_approved_is_blocked(self):
        self._raises(ApplicationState.DRAFT, ApplicationState.APPROVED)

    def test_draft_to_applied_is_blocked(self):
        self._raises(ApplicationState.DRAFT, ApplicationState.APPLIED)

    def test_documents_ready_to_draft_is_blocked(self):
        self._raises(ApplicationState.DOCUMENTS_READY, ApplicationState.DRAFT)

    def test_documents_ready_to_applied_is_blocked(self):
        self._raises(ApplicationState.DOCUMENTS_READY, ApplicationState.APPLIED)

    def test_approved_to_draft_is_blocked(self):
        self._raises(ApplicationState.APPROVED, ApplicationState.DRAFT)

    def test_approved_to_documents_ready_is_blocked(self):
        self._raises(ApplicationState.APPROVED, ApplicationState.DOCUMENTS_READY)
