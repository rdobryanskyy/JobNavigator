"""automatic-application routes: Applications, their review, Approval and Handoff.

A human-only route uses `backend.api.apply_guard.require_human` (ADR-0006).
"""
from fastapi import APIRouter

router = APIRouter(prefix="/apply", tags=["applications"])
