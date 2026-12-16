"""Pydantic schemas for Search Profile API."""
from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel


class SearchProfileCreate(BaseModel):
    name: str
    job_titles: list[str] = []
    skills: list[str] = []
    locations: list[str] = []
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    languages: list[str] = []
    experience_levels: list[str] = []
    is_active: bool = True


class SearchProfileResponse(BaseModel):
    id: int
    name: str
    job_titles: list[str]
    skills: list[str]
    locations: list[str]
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    languages: list[str]
    experience_levels: list[str]
    is_active: bool
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    model_config = {"from_attributes": True}
