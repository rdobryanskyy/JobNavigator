"""SQLAlchemy model for the jobs table."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Job(Base):
    """A normalized, deduplicated job posting."""

    __tablename__ = "jobs"

    id: int = Column(Integer, primary_key=True)
    title: str = Column(Text, nullable=False)
    normalized_title: str = Column(Text, nullable=False)
    company_name: str = Column(Text, nullable=False)
    normalized_company_name: str = Column(Text, nullable=False)
    location: str | None = Column(Text, nullable=True)
    description: str | None = Column(Text, nullable=True)
    url: str | None = Column(Text, nullable=True)
    language: str | None = Column(Text, nullable=True)
    salary_min: float | None = Column(Numeric, nullable=True)
    salary_max: float | None = Column(Numeric, nullable=True)
    salary_currency: str | None = Column(Text, nullable=True)
    experience_level: str | None = Column(Text, nullable=True)
    content_hash: str = Column(Text, nullable=False, unique=True)
    ai_score: float | None = Column(Numeric(5, 2), nullable=True)
    ai_score_explanation: str | None = Column(Text, nullable=True)
    scoring_status: str = Column(Text, nullable=False, default="pending")
    last_updated_from_source: datetime = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    posted_at: datetime | None = Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
