"""Fact tracer: map every fact in the generated CV back to its source in the Master CV.

AC-02: fact_sources has an entry for every fact in the generated Tailored CV.
AC-06: unverified_facts lists facts the AI added that are not traceable to the Master CV.
"""
from __future__ import annotations

import re


def _sentences(text: str) -> list[str]:
    """Split text into sentences (simple heuristic)."""
    return [s.strip() for s in re.split(r"[.!?\n]", text) if len(s.strip()) > 10]


def _keywords(sentence: str) -> set[str]:
    """Return lowercase significant words (len >= 4) from a sentence."""
    return {w.lower() for w in re.findall(r"\b\w{4,}\b", sentence)}


def trace_facts(
    generated_text: str,
    master_cv_text: str,
) -> tuple[dict[str, str], list[str]]:
    """Return (fact_sources, unverified_facts) for the generated text.

    For each sentence in the generated text:
    - If at least one keyword overlaps with the Master CV text, record it in
      fact_sources as "traceable".
    - Otherwise, add it to unverified_facts.

    Returns:
        fact_sources: dict mapping sentence → "Master CV" (source label).
        unverified_facts: list of sentences not traceable to the Master CV.
    """
    if not generated_text:
        return {}, []

    master_lower = master_cv_text.lower() if master_cv_text else ""
    sentences = _sentences(generated_text)

    fact_sources: dict[str, str] = {}
    unverified_facts: list[str] = []

    for sentence in sentences:
        kws = _keywords(sentence)
        if not kws:
            continue
        # Sentence is "traceable" when at least 2 significant keywords appear in
        # the Master CV. A single-keyword match is too weak and produces false
        # positives (finding #18, AC-02, AC-06).
        overlap_count = sum(1 for kw in kws if kw in master_lower)
        traceable = overlap_count >= 2
        if traceable:
            fact_sources[sentence] = "Master CV"
        else:
            unverified_facts.append(sentence)

    return fact_sources, unverified_facts
