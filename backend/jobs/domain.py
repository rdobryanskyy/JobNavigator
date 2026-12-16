"""Job domain: normalization, content hash, and scoring status.

AC-09: normalize_title and normalize_company_name produce consistent output
       for the same input. compute_content_hash returns a stable SHA-256
       for the same normalized text.
AC-11: ScoringStatus enum covers pending, scored, and unavailable.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from enum import Enum

# Legal entity suffixes common in German company names (case-insensitive).
_LEGAL_SUFFIXES: tuple[str, ...] = (
    r"\bgmbh\s*&\s*co\.?\s*kg\b",
    r"\bgmbh\b",
    r"\bag\b",
    r"\bse\b",
    r"\bkg\b",
    r"\boe\b",
    r"\binc\.?\b",
    r"\bltd\.?\b",
    r"\bllc\.?\b",
    r"\bcorp\.?\b",
    r"\bco\.?\b",
)
_LEGAL_SUFFIX_RE = re.compile(
    r"(?:" + "|".join(_LEGAL_SUFFIXES) + r")",
    re.IGNORECASE,
)

# Characters to strip from titles and company names before hashing.
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_MULTI_SPACE_RE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    """Apply shared normalization: lowercase, strip, collapse spaces."""
    text = unicodedata.normalize("NFKC", text)
    text = text.lower().strip()
    text = _MULTI_SPACE_RE.sub(" ", text)
    return text


def normalize_title(title: str) -> str:
    """Return a normalized job title for dedup comparison.

    Steps: NFKC → lowercase → strip punctuation → collapse spaces.
    """
    normalized = _normalize(title)
    normalized = _PUNCT_RE.sub(" ", normalized)
    normalized = _MULTI_SPACE_RE.sub(" ", normalized).strip()
    return normalized


def normalize_company_name(name: str) -> str:
    """Return a normalized company name for dedup comparison.

    Steps: NFKC → lowercase → remove legal entity suffixes → strip punctuation
           → collapse spaces.
    """
    normalized = _normalize(name)
    normalized = _LEGAL_SUFFIX_RE.sub("", normalized)
    normalized = _PUNCT_RE.sub(" ", normalized)
    normalized = _MULTI_SPACE_RE.sub(" ", normalized).strip()
    return normalized


def compute_content_hash(title: str, company_name: str, description: str) -> str:
    """Return a SHA-256 hex digest of the normalized job content.

    Inputs are normalized before hashing so that the same logical job
    produces the same hash regardless of minor text variation.
    """
    normalized_title = normalize_title(title)
    normalized_company = normalize_company_name(company_name)
    # Description is lowercased and whitespace-collapsed but not de-punctuated
    # so subtle wording differences still result in a different hash.
    normalized_desc = _normalize(description)
    payload = f"{normalized_title}|{normalized_company}|{normalized_desc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ScoringStatus(str, Enum):
    """AI scoring status of a job.

    - PENDING: job has not been scored yet.
    - SCORED: job has a valid ai_score from the cloud or local provider.
    - UNAVAILABLE: scoring was attempted but the AI provider was not available.
    """

    PENDING = "pending"
    SCORED = "scored"
    UNAVAILABLE = "unavailable"
