"""Cloud AI provider: scores jobs using the Claude API (Anthropic).

AC-11: Cloud provider returns ai_score (0.0–1.0) and ai_score_explanation.
"""
from __future__ import annotations

import json
import logging

import anthropic

from backend.ai.provider import ScoringResult
from backend.config import ANTHROPIC_API_KEY, CLOUD_AI_MODEL
from backend.jobs.domain import ScoringStatus

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """
You are an expert recruiter helping a Technical Lead / Solution Architect
find IT jobs in Germany. Given a job posting and a Search Profile, score
how well the job matches the profile.

Respond with ONLY a JSON object with two keys:
  "score": float between 0.0 and 1.0 (1.0 = perfect match)
  "explanation": one sentence explaining the score in English

Do not add any other text outside the JSON.
"""


class CloudAIProvider:
    """Scores jobs using the Anthropic Claude API."""

    def __init__(self, api_key: str = ANTHROPIC_API_KEY, model: str = CLOUD_AI_MODEL) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    def score(self, job: dict, profile: dict) -> ScoringResult:
        """Return a ScoringResult for the given job and profile."""
        user_content = json.dumps(
            {
                "job": {
                    "title": job.get("title"),
                    "company_name": job.get("company_name"),
                    "location": job.get("location"),
                    "description": (job.get("description") or "")[:2000],
                },
                "profile": {
                    "job_titles": profile.get("job_titles", []),
                    "skills": profile.get("skills", []),
                    "locations": profile.get("locations", []),
                    "experience_levels": profile.get("experience_levels", []),
                },
            },
            ensure_ascii=False,
        )
        message = self._client.messages.create(
            model=self._model,
            max_tokens=256,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        raw = message.content[0].text.strip()
        parsed = json.loads(raw)
        return ScoringResult(
            ai_score=float(parsed["score"]),
            explanation=str(parsed["explanation"]),
            scoring_status=ScoringStatus.SCORED,
        )

    def generate(self, *, prompt: str, context: dict) -> str:
        """Generate a document (CV, cover letter) using the cloud model."""
        message = self._client.messages.create(
            model=self._model,
            max_tokens=4096,
            messages=[{"role": "user", "content": f"{prompt}\n\nContext: {json.dumps(context)}"}],
        )
        return message.content[0].text
