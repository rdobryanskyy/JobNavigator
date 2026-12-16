"""Local AI provider: scoring and generation via LM Studio / Ollama.

Calls a local server that exposes an OpenAI-compatible /v1 API.
In Docker, the host machine is reachable via host.docker.internal.

AC-11: Local provider is used as scoring fallback when cloud is down.
"""
from __future__ import annotations

import json
import logging

import httpx

from backend.ai.provider import ScoringResult
from backend.config import LOCAL_AI_BASE_URL, LOCAL_AI_MODEL
from backend.jobs.domain import ScoringStatus

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """
You are an expert recruiter. Score how well the job matches the profile.
Respond with ONLY a JSON object: {"score": 0.0–1.0, "explanation": "one sentence"}.
"""


class LocalAIProvider:
    """Scores jobs and generates documents using a local LLM (LM Studio / Ollama)."""

    def __init__(
        self,
        base_url: str = LOCAL_AI_BASE_URL,
        model: str = LOCAL_AI_MODEL,
        timeout: float = 60.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    def _chat(self, messages: list[dict], max_tokens: int = 512) -> str:
        response = httpx.post(
            f"{self._base_url}/chat/completions",
            json={
                "model": self._model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": 0.3,
            },
            timeout=self._timeout,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    def score(self, job: dict, profile: dict) -> ScoringResult:
        """Score a job against a profile using the local LLM."""
        payload = json.dumps(
            {
                "job": {"title": job.get("title"), "description": (job.get("description") or "")[:1000]},
                "profile": {"skills": profile.get("skills", []), "job_titles": profile.get("job_titles", [])},
            }
        )
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": payload},
        ]
        raw = self._chat(messages, max_tokens=256)
        parsed = json.loads(raw.strip())
        return ScoringResult(
            ai_score=float(parsed["score"]),
            explanation=str(parsed.get("explanation", "")),
            scoring_status=ScoringStatus.SCORED,
        )

    def generate(self, *, prompt: str, context: dict) -> str:
        """Generate a CV or cover letter using the local LLM."""
        messages = [
            {"role": "user", "content": f"{prompt}\n\nContext:\n{json.dumps(context, ensure_ascii=False)}"},
        ]
        return self._chat(messages, max_tokens=4096)
