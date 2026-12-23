"""automatic-application routes: the queue, the Submissions and the stop of sending.

A human-only route uses `backend.api.apply_guard.require_human` (ADR-0006).
"""
from fastapi import APIRouter

router = APIRouter(prefix="/apply", tags=["sending"])
