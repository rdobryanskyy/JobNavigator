"""Pydantic schemas for Source Registry API (AC-04, AC-12, AC-13)."""
from __future__ import annotations

import datetime
from typing import Literal

from pydantic import BaseModel, field_validator

SUPPORTED_ADAPTER_TYPES = frozenset({"arbeitsagentur", "stepstone", "xing", "monster_de", "linkedin_de"})


class JobSourceCreate(BaseModel):
    name: str
    adapter_type: str
    url: str
    schedule: str | None = None
    is_enabled: bool = True

    @field_validator("url")
    @classmethod
    def url_must_not_be_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("url must not be empty (AC-04)")
        return v

    @field_validator("adapter_type")
    @classmethod
    def adapter_type_must_be_supported(cls, v: str) -> str:
        if v not in SUPPORTED_ADAPTER_TYPES:
            raise ValueError(
                f"adapter_type '{v}' is not supported. "
                f"Supported types: {sorted(SUPPORTED_ADAPTER_TYPES)}"
            )
        return v


class JobSourceUpdate(BaseModel):
    name: str | None = None
    adapter_type: str | None = None
    url: str | None = None
    schedule: str | None = None
    is_enabled: bool | None = None

    @field_validator("url")
    @classmethod
    def url_must_not_be_empty(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("url must not be empty (AC-04)")
        return v

    @field_validator("adapter_type")
    @classmethod
    def adapter_type_must_be_supported(cls, v: str | None) -> str | None:
        if v is not None and v not in SUPPORTED_ADAPTER_TYPES:
            raise ValueError(
                f"adapter_type '{v}' is not supported. "
                f"Supported types: {sorted(SUPPORTED_ADAPTER_TYPES)}"
            )
        return v


class JobSourcePage(BaseModel):
    items: list["JobSourceResponse"]
    has_next: bool = False
    has_prev: bool = False
    next_cursor: str | None = None


class JobSourceEnableRequest(BaseModel):
    is_enabled: bool


class JobSourceResponse(BaseModel):
    id: int
    name: str
    adapter_type: str
    url: str
    schedule: str | None
    is_enabled: bool
    health_status: str | None
    last_run_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_error: str | None
    last_processed_hash: str | None
    success_rate: float | None
    created_at: datetime.datetime | None
    updated_at: datetime.datetime | None

    class Config:
        from_attributes = True
