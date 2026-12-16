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


class GenerateDocumentsRequest(BaseModel):
    language: str = "de"


class GenerateDocumentsResponse(BaseModel):
    content: str
    language: str
    fact_sources: dict[str, str]
    unverified_facts: list[str]
    stale_warning: bool
