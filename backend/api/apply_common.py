"""The parts that the route files of automatic-application share."""
import uuid
from typing import Annotated

from fastapi import Depends, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from backend.accounts.owned import parse_uuid
from backend.api.apply_guard import require_human
from backend.api.errors import APIError
from backend.apply.domain.timing import _utc

human_only = [Depends(require_human)]


def _no_nul(text: str) -> str:
    if "\x00" in text:   # PostgreSQL has no such text
        raise ValueError("The text has a NUL character")
    return text


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_no_nul)]
Cursor = Annotated[str | None, Query(max_length=200)]
Limit = Annotated[int, Query(ge=1, le=100)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _invalid(field: str | None) -> APIError:
    return APIError(422, "apply.invalid_value", "A value is missing or not valid.",
                    {"field": field})


def _row_id(value: str, code: str, message: str) -> uuid.UUID:
    """An id with a wrong form is the id of no row."""
    row_id = parse_uuid(value)
    if row_id is None:
        raise APIError(404, code, message)
    return row_id


def _iso(moment) -> str | None:
    return _utc(moment).isoformat() if moment else None
