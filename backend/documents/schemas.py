"""Pydantic schemas for Document API (AC-02, AC-05, AC-06, AC-10, AC-14)."""
from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel


class MasterCVUpload(BaseModel):
    content: str
    format: str = "text"
    file_name: Optional[str] = None


class MasterCVResponse(BaseModel):
    id: int
    content: Optional[str] = None
    file_path: Optional[str] = None
    format: str
    file_name: Optional[str] = None
    version: int
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = {"from_attributes": True}


class MasterCVHistoryPage(BaseModel):
    items: list[MasterCVResponse]
    has_next: bool = False
    has_prev: bool = False
    next_cursor: Optional[str] = None


class GenerateDocumentsRequest(BaseModel):
    language: str = "de"


class TailoredCVResponse(BaseModel):
    id: int
    application_id: int
    master_cv_id: int
    job_id: int
    content: Optional[str] = None
    file_path: Optional[str] = None
    format: str
    language: str
    fact_sources: Optional[dict] = None
    unverified_facts: Optional[list[str]] = None
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = {"from_attributes": True}


class CoverLetterResponse(BaseModel):
    id: int
    application_id: int
    job_id: int
    content: Optional[str] = None
    file_path: Optional[str] = None
    format: str
    language: str
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = {"from_attributes": True}


class GeneratedDocumentsResponse(BaseModel):
    """Response for POST /applications/{id}/documents (GeneratedDocuments contract schema)."""

    application_id: int
    status: str
    tailored_cv: TailoredCVResponse
    cover_letter: CoverLetterResponse
