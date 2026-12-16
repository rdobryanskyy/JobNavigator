"""Document generation service: Tailored CV and Cover Letter with fact tracing.

AC-02: fact_sources JSON has an entry for every fact in the generated Tailored CV.
AC-05: Generation is blocked and raises MasterCVRequired when Master CV is absent.
AC-06: unverified_facts is non-empty when AI adds a fact not in Master CV.
AC-10: stale_warning is returned when last_updated_from_source > 7 days ago.
ADR-0010: This service never calls the Master CV write method.
"""
from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from backend.documents.fact_tracer import trace_facts
from backend.documents.repository import MasterCVNotFoundError

if TYPE_CHECKING:
    from backend.ai.provider import AIProvider
    from backend.documents.repository import DocumentRepository

logger = logging.getLogger(__name__)

_STALENESS_DAYS = 7


class MasterCVRequired(Exception):
    """Raised when no Master CV exists and generation is requested (AC-05)."""


@dataclass
class GenerationResult:
    """Result of generate(): the generated content plus tracing metadata."""

    content: str
    language: str
    fact_sources: dict[str, str] = field(default_factory=dict)
    unverified_facts: list[str] = field(default_factory=list)
    stale_warning: bool = False


class DocumentGenerationService:
    """Generate Tailored CVs and Cover Letters from the Master CV and job description.

    ADR-0010: This service reads the Master CV (get_current_master_cv) but never
    writes it. create_master_cv is called only by the upload handler (T16).
    """

    def __init__(
        self,
        *,
        doc_repo: "DocumentRepository",
        ai_provider: "AIProvider",
    ) -> None:
        self._doc_repo = doc_repo
        self._ai = ai_provider

    def generate(
        self,
        *,
        application_id: int,
        job: dict,
        language: str,
    ) -> GenerationResult:
        """Generate a Tailored CV for the application (AC-02, AC-05, AC-06, AC-10).

        Returns a GenerationResult with content, fact_sources, unverified_facts,
        and stale_warning.

        Raises MasterCVRequired when no Master CV is uploaded.
        """
        # AC-05: check Master CV exists before any other work.
        try:
            master_cv = self._doc_repo.get_current_master_cv()
        except MasterCVNotFoundError as exc:
            raise MasterCVRequired(
                "Cannot generate documents: no Master CV has been uploaded. "
                "Upload a Master CV first."
            ) from exc

        # AC-10: staleness check.
        stale_warning = _is_stale(job.get("last_updated_from_source"))

        master_content = master_cv.get("content") or ""

        prompt = (
            f"You are a professional CV writer. Using ONLY the information in the "
            f"Master CV provided, generate a tailored CV in {language} for the following job.\n\n"
            f"Job title: {job.get('title')}\n"
            f"Company: {job.get('company_name')}\n"
            f"Description: {(job.get('description') or '')[:1500]}\n\n"
            f"Master CV:\n{master_content}\n\n"
            f"Output only the CV text. Do not add information not in the Master CV."
        )
        context = {"master_cv": master_content, "job": job}
        generated_content = self._ai.generate_document(prompt=prompt, context=context)

        # AC-02, AC-06: trace every fact in the generated CV.
        fact_sources, unverified_facts = trace_facts(generated_content, master_content)

        return GenerationResult(
            content=generated_content,
            language=language,
            fact_sources=fact_sources,
            unverified_facts=unverified_facts,
            stale_warning=stale_warning,
        )

    def generate_cover_letter(
        self,
        *,
        job: dict,
        language: str,
        master_cv: dict,
    ) -> str:
        """Generate a Cover Letter from the Master CV and job description (AC-02, ADR-0009)."""
        master_content = master_cv.get("content") or ""
        prompt = (
            f"You are a professional cover letter writer. Using ONLY the information in the "
            f"Master CV provided, write a tailored cover letter in {language} for the following job.\n\n"
            f"Job title: {job.get('title')}\n"
            f"Company: {job.get('company_name')}\n"
            f"Description: {(job.get('description') or '')[:1000]}\n\n"
            f"Master CV:\n{master_content}\n\n"
            f"Output only the cover letter text. Do not add information not in the Master CV."
        )
        return self._ai.generate_document(
            prompt=prompt, context={"master_cv": master_content, "job": job}
        )


def _is_stale(last_updated: datetime.datetime | None) -> bool:
    """Return True when the job posting has not been seen for more than 7 days (AC-10)."""
    if last_updated is None:
        return False
    if last_updated.tzinfo is None:
        last_updated = last_updated.replace(tzinfo=datetime.timezone.utc)
    age = datetime.datetime.now(datetime.timezone.utc) - last_updated
    return age.days > _STALENESS_DAYS
