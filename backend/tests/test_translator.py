"""Translator feature tests.

Unit tests for backend/analyzer/translator.py (T1).
Route integration tests for backend/api/routes_translator.py (T2).

Run:
    DATABASE_URL=sqlite:///:memory: python3.10 -m pytest backend/tests/test_translator.py -v
"""
import uuid
import pytest
from unittest.mock import patch, MagicMock
from backend.models.db import Job


# ---------------------------------------------------------------------------
# Shared helper
# ---------------------------------------------------------------------------

def _make_job(db, *, description="Hello world", status="new"):
    """Create and persist a Job row in the test DB."""
    job = Job(
        id=uuid.uuid4(),
        external_id=f"ext-{uuid.uuid4()}",
        company="Acme GmbH",
        title="Software Engineer",
        description=description,
        status=status,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


# ---------------------------------------------------------------------------
# Unit tests — translator.translate() (T1)
# ---------------------------------------------------------------------------

def test_translate_empty_text(test_db):
    """translate('', 'en') raises ValueError (AC-05)."""
    from backend.analyzer.translator import translate
    with pytest.raises(ValueError, match="description_empty"):
        translate("", "en")


def test_translate_none_text(test_db):
    """translate(None, 'en') raises ValueError (AC-05)."""
    from backend.analyzer.translator import translate
    with pytest.raises(ValueError, match="description_empty"):
        translate(None, "en")


def test_translate_too_long(test_db):
    """translate(5001-char text, 'en') raises ValueError."""
    from backend.analyzer.translator import translate
    with pytest.raises(ValueError, match="description_too_long"):
        translate("x" * 5001, "en")


def test_translate_xss_sanitized(test_db):
    """Translated HTML is sanitized: <script> tags are removed (ADR-0002)."""
    from backend.analyzer.translator import translate
    with patch(
        "backend.analyzer.translator.GoogleTranslator"
    ) as mock_cls:
        mock_cls.return_value.translate.return_value = (
            "<script>alert(1)</script><p>OK</p>"
        )
        result = translate("Hallo Welt", "en")
    assert "<script>" not in result
    assert "OK" in result


def test_translate_service_error(test_db):
    """GoogleTranslator exception is wrapped in TranslationServiceError."""
    from backend.analyzer.translator import translate, TranslationServiceError
    with patch(
        "backend.analyzer.translator.GoogleTranslator"
    ) as mock_cls:
        mock_cls.return_value.translate.side_effect = Exception("throttled")
        with pytest.raises(TranslationServiceError):
            translate("Hallo Welt", "en")


def test_translate_happy_path(test_db):
    """translate() returns nh3-cleaned result on success (AC-01)."""
    from backend.analyzer.translator import translate
    with patch(
        "backend.analyzer.translator.GoogleTranslator"
    ) as mock_cls:
        mock_cls.return_value.translate.return_value = "<p>Hello</p>"
        result = translate("Hallo Welt", "en")
    assert result == "<p>Hello</p>"


# ---------------------------------------------------------------------------
# Route integration tests — POST /api/jobs/{job_id}/translate (T2)
# ---------------------------------------------------------------------------

@pytest.fixture
def _client(test_db, monkeypatch):
    """TestClient with a seeded API key; mimics r4_support.client."""
    from fastapi.testclient import TestClient
    from backend.models.db import Setting
    from unittest.mock import MagicMock

    _api_key = "translator-test-key"
    test_db.add(Setting(key="dashboard_api_key", value=_api_key))
    test_db.commit()

    import backend.main as main_mod
    monkeypatch.setattr(main_mod, "create_tables", lambda: None)
    monkeypatch.setattr(main_mod, "run_seeds", lambda: None)
    monkeypatch.setattr(main_mod, "cleanup_stale_runs", lambda: None)

    import backend.scheduler as sched_mod
    monkeypatch.setattr(sched_mod, "configure_scheduler", lambda: None)
    fake_sched = MagicMock()
    fake_sched.start = MagicMock()
    fake_sched.shutdown = MagicMock()
    monkeypatch.setattr(sched_mod, "scheduler", fake_sched)

    import backend.models.db as db_mod

    def _get_db():
        s = db_mod.SessionLocal()
        try:
            yield s
        finally:
            s.close()

    from backend.main import app
    from backend.models.db import get_db
    app.dependency_overrides[get_db] = _get_db

    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            c.headers.update({"X-API-Key": _api_key})
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


def _mock_translate(monkeypatch, return_value="<p>Translated</p>"):
    """Patch translator.translate so no real network call is made."""
    monkeypatch.setattr(
        "backend.api.routes_translator.translate",
        lambda text, target_lang: return_value,
    )


def test_route_happy_path_200(test_db, _client, monkeypatch):
    """POST /translate returns 200 with translated_text and target_lang (AC-01)."""
    _mock_translate(monkeypatch)
    job = _make_job(test_db, description="Wir suchen einen Software Engineer.")
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": "en"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "translated_text" in body
    assert body["target_lang"] == "en"


def test_route_job_not_found_404(test_db, _client, monkeypatch):
    """POST /translate returns 404 for an unknown job ID."""
    _mock_translate(monkeypatch)
    r = _client.post(
        f"/api/jobs/{uuid.uuid4()}/translate",
        json={"target_lang": "en"},
    )
    assert r.status_code == 404
    assert r.json()["code"] == "translator.job_not_found"


def test_route_description_empty_422(test_db, _client, monkeypatch):
    """POST /translate returns 422 when description is empty (AC-05)."""
    _mock_translate(monkeypatch)
    job = _make_job(test_db, description="")
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": "en"},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "translator.description_empty"


def test_route_description_too_long_422(test_db, _client, monkeypatch):
    """POST /translate returns 422 when description exceeds 5000 chars."""
    _mock_translate(monkeypatch)
    job = _make_job(test_db, description="x" * 5001)
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": "en"},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "translator.description_too_long"


def test_route_service_unavailable_503(test_db, _client, monkeypatch):
    """POST /translate returns 503 when TranslationServiceError is raised (AC-03)."""
    from backend.analyzer.translator import TranslationServiceError

    def _raise(text, target_lang):
        raise TranslationServiceError("throttled")

    monkeypatch.setattr("backend.api.routes_translator.translate", _raise)
    job = _make_job(test_db, description="Wir suchen einen Software Engineer.")
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": "en"},
    )
    assert r.status_code == 503
    assert r.json()["code"] == "translator.service_unavailable"


def test_route_unauthenticated_401(test_db, _client):
    """POST /translate returns 401 without a valid API key (AC-04)."""
    job = _make_job(test_db)
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": "en"},
        headers={"X-API-Key": ""},
    )
    assert r.status_code == 401


@pytest.mark.parametrize(
    "lang",
    ["en", "de", "uk", "es", "fr", "pl", "tr", "ar", "zh-CN", "pt"],
)
def test_route_all_10_langs(test_db, _client, monkeypatch, lang):
    """All 10 required target languages return 200 (AC-07)."""
    monkeypatch.setattr(
        "backend.api.routes_translator.translate",
        lambda text, target_lang: f"<p>Translated to {target_lang}</p>",
    )
    job = _make_job(test_db, description="Wir suchen einen Software Engineer.")
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": lang},
    )
    assert r.status_code == 200, f"Expected 200 for lang={lang}, got {r.status_code}"
    assert r.json()["target_lang"] == lang


def test_route_description_loading_422(test_db, _client, monkeypatch):
    """POST /translate returns 422 when description is None (AC-06)."""
    _mock_translate(monkeypatch)
    job = _make_job(test_db, description=None)
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": "en"},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "translator.description_empty"


@pytest.mark.parametrize(
    "bad_lang",
    ["", "x", "x" * 11],
    ids=["empty", "too_short", "too_long"],
)
def test_route_target_lang_boundary_422(test_db, _client, monkeypatch, bad_lang):
    """POST /translate returns 422 when target_lang fails length validation."""
    _mock_translate(monkeypatch)
    job = _make_job(test_db, description="Wir suchen einen Software Engineer.")
    r = _client.post(
        f"/api/jobs/{job.id}/translate",
        json={"target_lang": bad_lang},
    )
    assert r.status_code == 422
