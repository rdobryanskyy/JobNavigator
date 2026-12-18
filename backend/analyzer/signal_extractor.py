"""Extract structured signals from free-text job feedback using an LLM.

The result is a list of dicts with keys `category` and `normalized_value`.
On LLM error or timeout the function returns an empty list (AC-09, AC-15).

The LLM prompt is routed through the `signal_extraction` feature slot so the
user can configure a separate provider/model in Settings › Models.
"""
import asyncio
import logging
from backend.analyzer.llm_client import call_llm, resolve_llm_config
from backend.analyzer.model_json import parse_model_json
from backend.analyzer.prompt_fence import fence
from backend.models.db import SIGNAL_CATEGORIES

logger = logging.getLogger("jobnavigator.signal_extractor")

_SYSTEM = (
    "You are a signal extractor. "
    "Read the feedback text and identify specific hard blockers that prevent the "
    "Job Seeker from applying for the job. "
    "Return a JSON object with a single key 'signals'. "
    "The value is a list of objects, each with 'category' and 'normalized_value'. "
    f"Valid categories: {', '.join(SIGNAL_CATEGORIES)}. "
    "Use 'other' when no specific category fits. "
    "If no hard blocker can be identified, return {\"signals\": []}. "
    "Return only the JSON object, no prose."
)

# Spec NFR: LLM extraction latency ≤ 30 s.
_LLM_TIMEOUT = 30


async def extract_signals(feedback_text: str, job_description: str = "") -> list:
    """Extract hard-blocker signals from free-text feedback via an LLM call.

    Returns a list of dicts, each with keys 'category' and 'normalized_value'.
    Returns an empty list when the LLM times out, is unreachable, or returns
    no parseable signals (AC-09, AC-15).

    Args:
        feedback_text: Free-text feedback from the Job Seeker.
        job_description: Optional job description context.

    Returns:
        List of dicts with 'category' and 'normalized_value' keys.
    """
    prompt = fence(feedback_text, label="FEEDBACK")
    if job_description:
        prompt = f"{prompt}\n\n{fence(job_description, label='JOB DESCRIPTION')}"

    cfg = resolve_llm_config("signal_extraction")
    try:
        result = await asyncio.wait_for(
            call_llm(
                prompt,
                _SYSTEM,
                max_tokens=512,
                provider=cfg["provider"],
                model=cfg["model"],
                api_key=cfg["api_key"],
                effort=cfg.get("effort", ""),
            ),
            timeout=_LLM_TIMEOUT,
        )
    except Exception as exc:
        logger.warning("Signal extraction failed: %s", exc)
        return []

    text = (result.get("text") or "").strip()
    try:
        parsed = parse_model_json(text)
        signals = parsed.get("signals", [])
    except Exception:
        logger.warning("Signal extraction: could not parse LLM response: %r", text[:200])
        return []

    if not isinstance(signals, list):
        return []

    valid = []
    for item in signals:
        if not isinstance(item, dict):
            continue
        cat = item.get("category", "")
        val = (item.get("normalized_value") or "").strip()
        if cat in SIGNAL_CATEGORIES and val:
            valid.append({"category": cat, "normalized_value": val})

    return valid
