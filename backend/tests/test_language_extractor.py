"""Tests for language requirement extraction from job descriptions."""
import pytest


def test_extract_cefr_levels():
    """Extract explicit CEFR levels like 'German B2', 'English C1'."""
    from backend.analyzer.language_extractor import extract_languages

    text = "Requirements: German B2 level required, English C1 preferred."
    result = extract_languages(text)
    assert result["de"] == "B2"
    assert result["en"] == "C1"


def test_extract_german_cefr():
    """Extract CEFR levels written in German: 'Deutsch B2', 'Englisch C1'."""
    from backend.analyzer.language_extractor import extract_languages

    text = "Deutschkenntnisse mindestens B2, Englisch C1 erforderlich."
    result = extract_languages(text)
    assert result["de"] == "B2"
    assert result["en"] == "C1"


def test_extract_fluent_german():
    """'Fließende Deutschkenntnisse' maps to C1."""
    from backend.analyzer.language_extractor import extract_languages

    text = "Fließende Deutschkenntnisse in Wort und Schrift."
    result = extract_languages(text)
    assert result["de"] == "C1"


def test_extract_verhandlungssicher():
    """'Verhandlungssicher' (negotiation-level) maps to C2."""
    from backend.analyzer.language_extractor import extract_languages

    text = "Verhandlungssichere Deutschkenntnisse."
    result = extract_languages(text)
    assert result["de"] == "C2"


def test_extract_good_knowledge():
    """'Gute Deutschkenntnisse' maps to B1."""
    from backend.analyzer.language_extractor import extract_languages

    text = "Gute Deutschkenntnisse sind erforderlich."
    result = extract_languages(text)
    assert result["de"] == "B1"


def test_extract_very_good_knowledge():
    """'Sehr gute Englischkenntnisse' maps to B2."""
    from backend.analyzer.language_extractor import extract_languages

    text = "Sehr gute Englischkenntnisse."
    result = extract_languages(text)
    assert result["en"] == "B2"


def test_extract_native_speaker():
    """'Muttersprache' or 'native' maps to C2."""
    from backend.analyzer.language_extractor import extract_languages

    text = "German: native speaker. English C1."
    result = extract_languages(text)
    assert result["de"] == "C2"
    assert result["en"] == "C1"


def test_no_languages():
    """No language requirements in the text returns empty dict."""
    from backend.analyzer.language_extractor import extract_languages

    text = "We are looking for a Python developer with 3 years of experience."
    result = extract_languages(text)
    assert result == {}


def test_none_input():
    """None or empty input returns empty dict."""
    from backend.analyzer.language_extractor import extract_languages

    assert extract_languages(None) == {}
    assert extract_languages("") == {}


def test_highest_level_wins():
    """When a language appears several times, the highest level wins."""
    from backend.analyzer.language_extractor import extract_languages

    text = "German B1 is a minimum. German B2 is preferred."
    result = extract_languages(text)
    assert result["de"] == "B2"


def test_level_comparison():
    """CEFR levels compare correctly: A1 < A2 < B1 < B2 < C1 < C2."""
    from backend.analyzer.language_extractor import cefr_rank

    assert cefr_rank("A1") < cefr_rank("A2")
    assert cefr_rank("A2") < cefr_rank("B1")
    assert cefr_rank("B1") < cefr_rank("B2")
    assert cefr_rank("B2") < cefr_rank("C1")
    assert cefr_rank("C1") < cefr_rank("C2")


def test_language_match():
    """Check if user's levels meet the job requirements."""
    from backend.analyzer.language_extractor import language_match

    user = {"de": "B1", "en": "C1"}
    job_reqs = {"de": "B2", "en": "B2"}
    result = language_match(user, job_reqs)
    # German B1 < B2 required: gap
    assert result["de"]["met"] is False
    assert result["de"]["gap"] == 1
    # English C1 >= B2 required: match
    assert result["en"]["met"] is True
    assert result["en"]["gap"] == 0


def test_language_match_all_met():
    """All requirements met when user levels are equal or higher."""
    from backend.analyzer.language_extractor import language_match

    user = {"de": "B2", "en": "C1"}
    job_reqs = {"de": "B1", "en": "B2"}
    result = language_match(user, job_reqs)
    assert all(v["met"] for v in result.values())


def test_language_match_missing_language():
    """A language the user does not have counts as a gap from A1."""
    from backend.analyzer.language_extractor import language_match

    user = {"en": "C1"}
    job_reqs = {"de": "B2", "en": "B2"}
    result = language_match(user, job_reqs)
    assert result["de"]["met"] is False
    assert result["en"]["met"] is True


def test_apply_languages_to_job():
    """apply_languages_to_job sets lang_requirements on the job."""
    from backend.analyzer.language_extractor import apply_languages_to_job
    from types import SimpleNamespace

    job = SimpleNamespace(
        description="Deutsch B2 erforderlich, English C1.",
        lang_requirements=None,
    )
    apply_languages_to_job(job)
    assert job.lang_requirements == {"de": "B2", "en": "C1"}


def test_apply_languages_no_description():
    """No description leaves lang_requirements as None."""
    from backend.analyzer.language_extractor import apply_languages_to_job
    from types import SimpleNamespace

    job = SimpleNamespace(description=None, lang_requirements=None)
    apply_languages_to_job(job)
    assert job.lang_requirements is None
