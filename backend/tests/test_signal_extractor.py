"""T4: Unit tests for signal_extractor.py — monkeypatched LLM client.

Covers: AC-01 (happy path), AC-09 (empty / unparseable LLM reply),
AC-15 (LLM timeout or provider error), and invalid-category filtering.

resolve_llm_config reads the DB; patch it in every test so no DB session is needed.
"""
import asyncio
import json
import pytest

_FAKE_CFG = {"provider": "test", "model": "test-model", "api_key": "", "effort": ""}


async def test_extract_signals_happy_path(monkeypatch):
    """extract_signals returns valid signals from a well-formed LLM response (AC-01, AC-03)."""
    from backend.analyzer.signal_extractor import extract_signals

    payload = json.dumps({"signals": [
        {"category": "language_gap", "normalized_value": "German C1 required, have B1"},
    ]})

    async def _fake_llm(*args, **kwargs):
        return {"text": payload, "usage": {}, "provider": "test", "model": "test"}

    monkeypatch.setattr("backend.analyzer.signal_extractor.call_llm", _fake_llm)
    monkeypatch.setattr("backend.analyzer.signal_extractor.resolve_llm_config",
                        lambda *a, **kw: _FAKE_CFG)

    result = await extract_signals("This job requires C1 German, I have B1")

    assert len(result) == 1
    assert result[0]["category"] == "language_gap"
    assert result[0]["normalized_value"] == "German C1 required, have B1"


async def test_extract_signals_timeout_returns_empty(monkeypatch):
    """extract_signals returns [] when call_llm raises TimeoutError (AC-15)."""
    from backend.analyzer.signal_extractor import extract_signals

    async def _fake_llm(*args, **kwargs):
        raise asyncio.TimeoutError()

    monkeypatch.setattr("backend.analyzer.signal_extractor.call_llm", _fake_llm)
    monkeypatch.setattr("backend.analyzer.signal_extractor.resolve_llm_config",
                        lambda *a, **kw: _FAKE_CFG)

    result = await extract_signals("Some feedback text")
    assert result == []


async def test_extract_signals_provider_error_returns_empty(monkeypatch):
    """extract_signals returns [] when call_llm raises a RuntimeError (AC-09, AC-15)."""
    from backend.analyzer.signal_extractor import extract_signals

    async def _fake_llm(*args, **kwargs):
        raise RuntimeError("LLM provider is unavailable")

    monkeypatch.setattr("backend.analyzer.signal_extractor.call_llm", _fake_llm)
    monkeypatch.setattr("backend.analyzer.signal_extractor.resolve_llm_config",
                        lambda *a, **kw: _FAKE_CFG)

    result = await extract_signals("Some feedback")
    assert result == []


async def test_extract_signals_empty_list_fallback(monkeypatch):
    """extract_signals returns [] when LLM returns no signals (AC-09)."""
    from backend.analyzer.signal_extractor import extract_signals

    payload = json.dumps({"signals": []})

    async def _fake_llm(*args, **kwargs):
        return {"text": payload, "usage": {}, "provider": "test", "model": "test"}

    monkeypatch.setattr("backend.analyzer.signal_extractor.call_llm", _fake_llm)
    monkeypatch.setattr("backend.analyzer.signal_extractor.resolve_llm_config",
                        lambda *a, **kw: _FAKE_CFG)

    result = await extract_signals("Not sure why this job is not suitable")
    assert result == []


async def test_extract_signals_filters_invalid_categories(monkeypatch):
    """extract_signals drops items whose category is not in SIGNAL_CATEGORIES."""
    from backend.analyzer.signal_extractor import extract_signals

    payload = json.dumps({"signals": [
        {"category": "invalid_category", "normalized_value": "Some value"},
        {"category": "language_gap", "normalized_value": "German C1 required, have B1"},
    ]})

    async def _fake_llm(*args, **kwargs):
        return {"text": payload, "usage": {}, "provider": "test", "model": "test"}

    monkeypatch.setattr("backend.analyzer.signal_extractor.call_llm", _fake_llm)
    monkeypatch.setattr("backend.analyzer.signal_extractor.resolve_llm_config",
                        lambda *a, **kw: _FAKE_CFG)

    result = await extract_signals("This job needs C1 German")

    assert len(result) == 1
    assert result[0]["category"] == "language_gap"


async def test_extract_signals_multiple_valid_signals(monkeypatch):
    """extract_signals returns all valid signals from a multi-signal response."""
    from backend.analyzer.signal_extractor import extract_signals

    payload = json.dumps({"signals": [
        {"category": "language_gap", "normalized_value": "German C1 required, have B1"},
        {"category": "domain_mismatch", "normalized_value": "Environmental law required"},
    ]})

    async def _fake_llm(*args, **kwargs):
        return {"text": payload, "usage": {}, "provider": "test", "model": "test"}

    monkeypatch.setattr("backend.analyzer.signal_extractor.call_llm", _fake_llm)
    monkeypatch.setattr("backend.analyzer.signal_extractor.resolve_llm_config",
                        lambda *a, **kw: _FAKE_CFG)

    result = await extract_signals("Needs C1 German and environmental law knowledge")

    assert len(result) == 2
    categories = {s["category"] for s in result}
    assert "language_gap" in categories
    assert "domain_mismatch" in categories
