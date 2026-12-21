"""REST endpoint for the translator feature.

Implements: POST /jobs/{job_id}/translate
Contract: docs/features/translator/contracts/openapi.yaml

All endpoints require a Bearer token (enforced by the auth middleware in
main.py). Account scoping is handled by the ORM middleware automatically.
"""
import logging
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from backend.models.db import get_db, Job
from backend.api.errors import APIError
from backend.analyzer.translator import translate, TranslationServiceError

logger = logging.getLogger("jobnavigator.routes_translator")

router = APIRouter(prefix="/jobs", tags=["translator"])


class TranslateRequest(BaseModel):
    target_lang: str = Field(..., min_length=2, max_length=10)


class TranslateResponse(BaseModel):
    translated_text: str
    target_lang: str


@router.post("/{job_id}/translate", response_model=TranslateResponse)
def translate_job(
    job_id: str,
    body: TranslateRequest,
    db: Session = Depends(get_db),
):
    """Translate the description of job_id to body.target_lang.

    Flow: DB read → validate description → translate → sanitize → return.
    Returns 200 with translated_text and target_lang on success.
    Returns 404 when job_id does not exist.
    Returns 422 when description is empty or exceeds 5000 characters.
    Returns 503 when the translation service fails.
    """
    job = db.query(Job).filter_by(id=job_id).first()
    if job is None:
        raise APIError(404, "translator.job_not_found", "Job not found.")

    if not job.description or not str(job.description).strip():
        raise APIError(
            422,
            "translator.description_empty",
            "No description to translate.",
        )

    if len(job.description) > 5000:
        raise APIError(
            422,
            "translator.description_too_long",
            "Description exceeds 5000 characters. Translation is not possible.",
            details={"max_length": 5000, "actual_length": len(job.description)},
        )

    try:
        translated_text = translate(job.description, body.target_lang)
    except TranslationServiceError:
        raise APIError(
            503,
            "translator.service_unavailable",
            "Translation temporarily unavailable. Try again later.",
        )
    except ValueError as exc:
        raise APIError(422, f"translator.{exc}", str(exc))

    return TranslateResponse(
        translated_text=translated_text,
        target_lang=body.target_lang,
    )
