"""Domain module for job description translation.

Implements: translate(text, target_lang) -> sanitized HTML string.

The function validates input, calls Google Translate via deep-translator,
and returns the nh3-sanitized result.

ADR-0001: deep-translator GoogleTranslator
ADR-0002: nh3.clean() for XSS sanitization
"""
import time
import logging

from deep_translator import GoogleTranslator
import nh3

logger = logging.getLogger("jobnavigator.translator")

_MAX_LEN = 5000


class TranslationServiceError(Exception):
    """The external translation service failed or was throttled."""


def translate(text: str, target_lang: str) -> str:
    """Translate text to target_lang. Return nh3-sanitized HTML.

    Raises:
        ValueError("description_empty"): when text is None or empty after strip.
        ValueError("description_too_long"): when len(text) > 5000.
        TranslationServiceError: when the external service raises any exception.
    """
    if not text or not str(text).strip():
        raise ValueError("description_empty")
    if len(text) > _MAX_LEN:
        raise ValueError("description_too_long")

    t0 = time.monotonic()
    success = False
    try:
        translated = GoogleTranslator(source="auto", target=target_lang).translate(text)
        sanitized = nh3.clean(translated)
        success = True
        return sanitized
    except Exception as exc:
        raise TranslationServiceError(str(exc)) from exc
    finally:
        duration_ms = int((time.monotonic() - t0) * 1000)
        logger.info(
            "module=translator target_lang=%s duration_ms=%d success=%s",
            target_lang,
            duration_ms,
            success,
        )
