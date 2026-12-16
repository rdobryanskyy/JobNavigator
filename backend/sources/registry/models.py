"""SQLAlchemy model for the job_sources table."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class JobSource(Base):
    """Persistent record of a configured job board adapter."""

    __tablename__ = "job_sources"

    id: int = Column(Integer, primary_key=True)
    name: str = Column(Text, nullable=False)
    adapter_type: str = Column(Text, nullable=False)
    url: str = Column(Text, nullable=False)
    schedule: str | None = Column(Text, nullable=True)
    is_enabled: bool = Column(Boolean, nullable=False, default=True)

    # Health fields updated after each scraping run.
    health_status: str | None = Column(Text, nullable=True)
    last_run_at: datetime | None = Column(DateTime(timezone=True), nullable=True)
    last_success_at: datetime | None = Column(DateTime(timezone=True), nullable=True)
    last_error: str | None = Column(Text, nullable=True)
    last_processed_hash: str | None = Column(Text, nullable=True)
    success_rate: float | None = Column(Numeric(5, 2), nullable=True)

    created_at: datetime = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
