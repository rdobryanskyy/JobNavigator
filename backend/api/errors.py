"""Application error class for the OpenAPI Error schema (code + message + details)."""
from __future__ import annotations

from typing import Any


class APIError(Exception):
    """Raise this to return a structured error response.

    The FastAPI exception handler in main.py converts this to the OpenAPI
    Error schema: {"code": "...", "message": "...", "details": ...}.
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
