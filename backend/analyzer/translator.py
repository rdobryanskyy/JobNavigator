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

_CHUNK_SIZE = 4900  # stay below the library's 5000-char hard limit


class TranslationServiceError(Exception):
    """The external translation service failed or was throttled."""


def _split_chunks(text: str, max_len: int = _CHUNK_SIZE) -> list[str]:
    """Split text into chunks of at most max_len characters.

    The function splits on double newlines first, then single newlines,
    then spaces. This keeps semantic units together where possible.
    """
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_len:
        # Try to split at the last double newline within the limit.
        cut = remaining.rfind("\n\n", 0, max_len)
        if cut == -1:
            cut = remaining.rfind("\n", 0, max_len)
        if cut == -1:
            cut = remaining.rfind(" ", 0, max_len)
        if cut == -1:
            cut = max_len
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


def translate(text: str, target_lang: str) -> str:
    """Translate text to target_lang. Return nh3-sanitized HTML.

    Long texts are split into chunks and translated in sequence.

    Raises:
        ValueError("description_empty"): when text is None or empty after strip.
        TranslationServiceError: when the external service raises any exception.
    """
    if not text or not str(text).strip():
        raise ValueError("description_empty")

    chunks = _split_chunks(str(text))
    translator = GoogleTranslator(source="auto", target=target_lang)

    t0 = time.monotonic()
    success = False
    try:
        translated_parts = []
        for i, chunk in enumerate(chunks):
            if i > 0:
                time.sleep(0.25)  # stay well under the 5 req/s free-API limit
            translated_parts.append(translator.translate(chunk))
        translated = "\n\n".join(p for p in translated_parts if p)
        sanitized = nh3.clean(translated)
        success = True
        return sanitized
    except Exception as exc:
        raise TranslationServiceError(str(exc)) from exc
    finally:
        duration_ms = int((time.monotonic() - t0) * 1000)
        logger.info(
            "module=translator target_lang=%s chunks=%d duration_ms=%d success=%s",
            target_lang,
            len(chunks),
            duration_ms,
            success,
        )
