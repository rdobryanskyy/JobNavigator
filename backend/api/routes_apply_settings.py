"""automatic-application routes: Send Limits, Blocklist, Verified Answer and sources.

A human-only route uses `backend.api.apply_guard.require_human` (ADR-0006).
"""
from fastapi import APIRouter

router = APIRouter(prefix="/apply", tags=["apply-settings"])
