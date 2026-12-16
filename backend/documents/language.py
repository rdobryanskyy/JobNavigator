"""Language detection for job postings and document generation.

ADR-0009: Auto-detect language from job description; default to German for German boards.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_GERMAN_BOARD_ADAPTERS = {"arbeitsagentur", "stepstone", "xing", "monster_de"}


def detect_language(text: str, *, adapter_type: str | None = None) -> str:
    """Detect the primary language of the text.

    Returns "de" for German boards when detection is not confident.
    Returns "en" or "de" based on langdetect for other text.
    """
    if adapter_type and adapter_type.lower() in _GERMAN_BOARD_ADAPTERS:
        return "de"

    if not text or len(text.strip()) < 20:
        return "de"  # Default for German context (spec §2).

    try:
        from langdetect import detect, LangDetectException
        lang = detect(text)
        # Normalize to two-letter ISO 639-1 codes.
        return lang[:2].lower()
    except Exception:
        logger.debug("Language detection failed; defaulting to 'de'.")
        return "de"
