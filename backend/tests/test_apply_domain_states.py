"""T3: Application and Submission states, JSON shapes, and the purity of `backend/apply/domain/`.

Sources: SAD §5 (states), events.md (results of `submission_finished`), openapi.yaml (names, and
the states that each command accepts). A pair of states that is not in a table below is forbidden.
"""
import ast
import importlib
import subprocess
import sys
from itertools import product
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DOMAIN_DIR = REPO_ROOT / "backend" / "apply" / "domain"
FORBIDDEN_IMPORTS = {"sqlalchemy", "playwright", "llm_client"}

APPLICATION_TRANSITIONS = {
    "preparing": {"paused", "needs_input", "ready", "handoff", "withdrawn"},
    "paused": {"preparing", "withdrawn"},
    "needs_input": {"preparing", "ready", "closed", "withdrawn"},
    "ready": {"preparing", "needs_input", "approved", "closed", "withdrawn"},
    # `approved`: a Submission is queued or runs
    "approved": {"preparing", "needs_input", "ready", "submitted", "unconfirmed", "handoff",
                 "closed", "withdrawn"},
    "unconfirmed": {"submitted", "ready"},                  # AC-21
    "handoff": {"preparing", "submitted", "withdrawn"},     # AC-26, AC-37, AC-38
    "withdrawn": {"preparing"},                             # AC-37
    "submitted": set(),
    "closed": set(),
}

SUBMISSION_TRANSITIONS = {
    "queued": {"running", "cancelled"},
    "running": {"clicking", "failed", "handoff", "cancelled"},
    "clicking": {"confirmed", "unconfirmed", "handoff"},    # no retry, no cancel after the click
    "unconfirmed": {"confirmed", "failed"},                 # AC-21
    "confirmed": set(),
    "failed": set(),
    "handoff": set(),
    "cancelled": set(),
}

# openapi.yaml ReasonCode, without `hidden`: the database never holds that value
STORED_REASON_CODES = {
    "channel_unsupported", "form_unreadable", "captcha_required", "login_required",
    "form_structure_unknown", "value_rejected", "technical_failure", "content_changed",
    "approval_expired", "vacancy_closed", "blocklist_match", "company_similar",
    "employer_unknown", "role_similar", "answer_not_verified", "score_below_minimum",
    "ats_not_allowed", "consent_not_allowed", "source_not_trusted", "daily_limit_reached",
    "sending_stopped", "unattended_off", "removed_from_queue", "not_received",
    "ai_unavailable", "answer_removed",
}


def _domain(name):
    return importlib.import_module(f"backend.apply.domain.{name}")


# ── states ──────────────────────────────────────────────────────────────────

def test_application_statuses_match_the_contract():
    states = _domain("states")
    assert set(states.APPLICATION_STATUSES) == set(APPLICATION_TRANSITIONS)


def test_submission_statuses_match_the_contract():
    states = _domain("states")
    assert set(states.SUBMISSION_STATUSES) == set(SUBMISSION_TRANSITIONS)


def test_reason_codes_match_the_contract():
    states = _domain("states")
    assert set(states.REASON_CODES) == STORED_REASON_CODES


@pytest.mark.parametrize("old,new", list(product(APPLICATION_TRANSITIONS, repeat=2)))
def test_application_transition_table(old, new):
    states = _domain("states")
    assert states.can_transition_application(old, new) is (new in APPLICATION_TRANSITIONS[old])


@pytest.mark.parametrize("old,new", list(product(SUBMISSION_TRANSITIONS, repeat=2)))
def test_submission_transition_table(old, new):
    states = _domain("states")
    assert states.can_transition_submission(old, new) is (new in SUBMISSION_TRANSITIONS[old])


@pytest.mark.parametrize("old,new", [("ready", "nonsense"), ("nonsense", "ready")])
def test_an_unknown_status_has_no_transition(old, new):
    states = _domain("states")
    assert states.can_transition_application(old, new) is False
    assert states.can_transition_submission(old, new) is False


@pytest.mark.parametrize("status,reason,expected", [
    ("confirmed", None, "submitted"),
    ("unconfirmed", None, "unconfirmed"),
    ("failed", "technical_failure", "handoff"),             # AC-30
    ("failed", "not_received", "ready"),                    # AC-21
    ("handoff", "captcha_required", "handoff"),             # AC-10
    ("handoff", "login_required", "handoff"),
    ("handoff", "form_structure_unknown", "handoff"),
    ("handoff", "value_rejected", "handoff"),
    ("cancelled", "content_changed", "preparing"),          # AC-05
    ("cancelled", "vacancy_closed", "closed"),              # AC-06
    ("cancelled", "answer_removed", "needs_input"),         # AC-40
    ("cancelled", "approval_expired", "ready"),             # AC-05
    ("cancelled", "blocklist_match", "ready"),
    ("cancelled", "removed_from_queue", "ready"),
    ("cancelled", "sending_stopped", "ready"),
    ("cancelled", "unattended_off", "ready"),
])
def test_application_status_after_a_submission_result(status, reason, expected):
    states = _domain("states")
    assert states.application_status_after(status, reason) == expected


@pytest.mark.parametrize("status", ["queued", "running", "clicking"])
def test_an_open_submission_has_no_result(status):
    states = _domain("states")
    with pytest.raises(ValueError):
        states.application_status_after(status, None)


# ── shapes: the JSON elements use the field names of the contract ───────────

@pytest.mark.parametrize("shape,fields", [
    ("Question", {"question_id", "text", "required", "options", "kind", "country", "value",
                  "source", "verified_answer_id"}),
    ("Consent", {"consent_id", "text", "required", "accepted"}),
    ("Fact", {"fact_id", "text", "document", "source", "source_ref"}),
    ("OpenItem", {"kind", "ref_id", "suggested_answer"}),
    # `form_structure`: what the form asks, before an answer exists
    ("FormStructure", {"questions", "consents"}),
    ("FormQuestion", {"question_id", "text", "required", "options"}),
    ("FormConsent", {"consent_id", "text", "required"}),
])
def test_shape_has_the_contract_fields(shape, fields):
    shapes = _domain("shapes")
    assert set(getattr(shapes, shape).__annotations__) == fields


# ── purity ──────────────────────────────────────────────────────────────────

def _imported_names(path):
    """All dotted name parts that the import statements of one file use."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""] + [alias.name for alias in node.names]
        else:
            continue
        names.update(part for module in modules for part in module.split("."))
    return names


def test_domain_source_has_no_database_browser_or_model_import():
    files = sorted(DOMAIN_DIR.rglob("*.py"))
    missing = {"states.py", "shapes.py", "timing.py", "conditions.py"} - {f.name for f in files}
    assert not missing, f"missing domain modules: {sorted(missing)}"
    bad = {f.name: sorted(_imported_names(f) & FORBIDDEN_IMPORTS) for f in files}
    assert {name: found for name, found in bad.items() if found} == {}


def test_domain_import_loads_no_database_browser_or_model_module():
    """A fresh interpreter also finds an indirect import."""
    code = (
        "import sys\n"
        "import backend.apply.domain.states, backend.apply.domain.shapes\n"
        "import backend.apply.domain.timing, backend.apply.domain.conditions\n"
        f"bad = {sorted(FORBIDDEN_IMPORTS)!r}\n"
        "print(sorted(m for m in sys.modules if set(m.split('.')) & set(bad)))\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"
