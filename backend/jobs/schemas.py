"""Pydantic schemas for the Job API (AC-01, AC-11)."""
from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel


class JobResponse(BaseModel):
    id: int
    title: str
    normalized_title: str
    company_name: str
    normalized_company_name: str
    location: Optional[str] = None
    description: Optional[str] = None
    url: Optional[str] = None
    language: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    experience_level: Optional[str] = None
    ai_score: Optional[float] = None
    ai_score_explanation: Optional[str] = None
    scoring_status: str
    content_hash: str
    last_updated_from_source: Optional[datetime.datetime] = None
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = {"from_attributes": True}


class JobListResponse(BaseModel):
    items: list[JobResponse]
    ai_scoring_unavailable: bool
    total: int
    has_next: bool = False
    has_prev: bool = False
    next_cursor: Optional[str] = None
