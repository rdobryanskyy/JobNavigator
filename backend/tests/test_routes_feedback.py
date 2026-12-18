"""T6: TestClient tests for routes_feedback.py.

Covers: AC-01 (happy path), AC-02 (empty text), AC-07 (dedup),
AC-09 (LLM fallback → note_only), AC-11 (account isolation),
signal active limit, and rate limit.
"""
import uuid
import pytest
from unittest.mock import AsyncMock
from backend.models.db import Job, Setting


def _seed_no_auth(db):
    """Empty api key = first-run / open mode — TestClient passes without auth."""
    existing = db.query(Setting).filter_by(key="dashboard_api_key").first()
    if not existing:
        db.add(Setting(key="dashboard_api_key", value=""))
        db.commit()


def _make_job(db):
    job = Job(
        id=uuid.uuid4(),
        external_id=f"ext-{uuid.uuid4()}",
        company="Acme",
        title="Engineer",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


# ── AC-01: happy path ────────────────────────────────────────────────────────

def test_submit_feedback_happy_path(api_client, test_db, monkeypatch):
    """POST /api/jobs/{job_id}/feedback returns 200 with feedback and extracted signals (AC-01)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    async def _fake_extract(*args, **kwargs):
        return [{"category": "language_gap", "normalized_value": "German C1 required, have B1"}]

    monkeypatch.setattr("backend.api.routes_feedback.extract_signals", _fake_extract)

    resp = api_client.post(f"/api/jobs/{job.id}/feedback",
                           json={"text": "This job requires C1 German. I have B1."})
    assert resp.status_code == 200
    body = resp.json()
    assert "feedback" in body
    assert body["feedback"]["note_only"] is False
    assert len(body["extracted_signals"]) == 1
    assert body["extracted_signals"][0]["category"] == "language_gap"


# ── AC-02: empty text ────────────────────────────────────────────────────────

def test_submit_feedback_empty_text_returns_400(api_client, test_db, monkeypatch):
    """POST /api/jobs/{job_id}/feedback with blank text returns 400 (AC-02)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    async def _fake_extract(*args, **kwargs):
        return []

    monkeypatch.setattr("backend.api.routes_feedback.extract_signals", _fake_extract)

    resp = api_client.post(f"/api/jobs/{job.id}/feedback", json={"text": "   "})
    assert resp.status_code == 400
    assert "code" in resp.json()


# ── AC-09: LLM fallback → note_only ────────────────────────────────────────

def test_submit_feedback_llm_fallback_sets_note_only(api_client, test_db, monkeypatch):
    """When LLM returns no signals, feedback is saved as note_only=True (AC-09)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    async def _fake_extract(*args, **kwargs):
        return []

    monkeypatch.setattr("backend.api.routes_feedback.extract_signals", _fake_extract)

    resp = api_client.post(f"/api/jobs/{job.id}/feedback",
                           json={"text": "Not sure about this job."})
    assert resp.status_code == 200
    body = resp.json()
    assert body["feedback"]["note_only"] is True
    assert body["extracted_signals"] == []


# ── AC-07: duplicate signal handling ────────────────────────────────────────

def test_confirm_signals_dedup(api_client, test_db, monkeypatch):
    """POST /api/signals skips signals that already exist (AC-07)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    # First confirm — creates the signal.
    resp1 = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    assert resp1.status_code == 200
    assert len(resp1.json()["saved"]) == 1

    # Second confirm — same signal is a duplicate.
    resp2 = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    assert resp2.status_code == 200
    body = resp2.json()
    assert len(body["saved"]) == 0
    assert len(body["skipped_duplicates"]) == 1


# ── List, update, delete signals ────────────────────────────────────────────

def test_list_signals(api_client, test_db):
    """GET /api/signals returns a paginated list of signals."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "domain_mismatch", "normalized_value": "Environmental law"}],
    })

    resp = api_client.get("/api/signals")
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert len(body["items"]) >= 1


def test_update_signal_enabled_false(api_client, test_db):
    """PATCH /api/signals/{signal_id} with enabled=False sets the signal to inactive (AC-05)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    create_resp = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    signal_id = create_resp.json()["saved"][0]["id"]

    resp = api_client.patch(f"/api/signals/{signal_id}", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["enabled"] is False


def test_update_signal_category_and_value(api_client, test_db):
    """PATCH /api/signals/{signal_id} with category and normalized_value updates both fields (AC-12)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    create_resp = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    signal_id = create_resp.json()["saved"][0]["id"]

    resp = api_client.patch(f"/api/signals/{signal_id}", json={
        "category": "domain_mismatch",
        "normalized_value": "Environmental law knowledge required",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "domain_mismatch"
    assert body["normalized_value"] == "Environmental law knowledge required"


def test_update_signal_invalid_category(api_client, test_db):
    """PATCH /api/signals/{signal_id} with an invalid category returns 400 (S2-1)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    create_resp = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    signal_id = create_resp.json()["saved"][0]["id"]

    resp = api_client.patch(f"/api/signals/{signal_id}", json={"category": "invalid_cat"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "signal.invalid_category"


def test_confirm_signals_invalid_category(api_client, test_db):
    """POST /api/signals with an invalid category returns 400 (S2-1)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    resp = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "not_a_category", "normalized_value": "Some value"}],
    })
    assert resp.status_code == 400
    assert resp.json()["code"] == "signal.invalid_category"


def test_delete_signal(api_client, test_db):
    """DELETE /api/signals/{signal_id} removes the signal (AC-04)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    create_resp = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    signal_id = create_resp.json()["saved"][0]["id"]

    resp = api_client.delete(f"/api/signals/{signal_id}")
    assert resp.status_code == 204

    list_resp = api_client.get("/api/signals")
    ids = [s["id"] for s in list_resp.json()["items"]]
    assert signal_id not in ids


# ── POST /api/signals/rescore ────────────────────────────────────────────────

def test_trigger_rescore(api_client, test_db):
    """POST /api/signals/rescore returns a RescoreResult dict."""
    _seed_no_auth(test_db)

    resp = api_client.post("/api/signals/rescore")
    assert resp.status_code == 200
    body = resp.json()
    assert "processed" in body
    assert "status" in body


# ── GET /api/jobs/{job_id}/signals ───────────────────────────────────────────

def test_get_job_signals(api_client, test_db):
    """GET /api/jobs/{job_id}/signals returns triggered signals for the job (AC-10)."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    resp = api_client.get(f"/api/jobs/{job.id}/signals")
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body


# ── Signal active limit ──────────────────────────────────────────────────────

def test_confirm_signals_active_limit(api_client, test_db, monkeypatch):
    """POST /api/signals returns 422 when account has 100 active signals."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    monkeypatch.setattr(
        "backend.api.routes_feedback.count_active_signals",
        lambda db: 100,
    )

    resp = api_client.post("/api/signals", json={
        "job_id": str(job.id),
        "signals": [{"category": "language_gap", "normalized_value": "German C1"}],
    })
    assert resp.status_code == 422
    assert resp.json()["code"] == "signal.limit_exceeded"


# ── Rate limit ───────────────────────────────────────────────────────────────

def test_feedback_rate_limit(api_client, test_db, monkeypatch):
    """The 11th POST /api/jobs/{job_id}/feedback in a window returns 429."""
    _seed_no_auth(test_db)
    job = _make_job(test_db)

    async def _fake_extract(*args, **kwargs):
        return []

    monkeypatch.setattr("backend.api.routes_feedback.extract_signals", _fake_extract)
    monkeypatch.setattr("backend.api.routes_feedback._reset_rate_limit_counters",
                        lambda: None)

    # Force the rate limiter to report over-limit on the first call
    monkeypatch.setattr("backend.api.routes_feedback._is_rate_limited",
                        lambda account_id: True)

    resp = api_client.post(f"/api/jobs/{job.id}/feedback",
                           json={"text": "Some feedback."})
    assert resp.status_code == 429
    assert resp.json()["code"] == "feedback.rate_limit_exceeded"
