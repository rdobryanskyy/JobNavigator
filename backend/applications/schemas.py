"""Pydantic schemas for Application API (AC-03, AC-07, AC-08)."""
from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel


class ApplicationCreate(BaseModel):
    job_id: int
    notes: Optional[str] = None


class ApplicationResponse(BaseModel):
    id: int
    job_id: int
    status: str
    notes: Optional[str] = None
    stale_job_acknowledged: bool = False
    submitted_at: Optional[datetime.datetime] = None
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = {"from_attributes": True}
