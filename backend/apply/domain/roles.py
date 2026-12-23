"""Job title comparison for the same role at one company (AC-23)."""
import re

from backend.apply.domain.text import SIMILAR_LIKENESS, likeness, normalize_text

# "(m/w/d)", "f/m/x", "(all genders)": it says nothing about the role.
_GENDER = r"(?:männlich|weiblich|diverse?|female|male|[mwfdxi*])"
_GENDER_MARKER = re.compile(
    rf"[(\[]\s?(?:{_GENDER}(?:\s?[/|,-]\s?{_GENDER}){{1,4}}|all genders|gn)\s?[)\]]"
    r"|(?<!\w)[mwfdx](?:\s?[/|]\s?[mwfdx*]){1,3}(?!\w)", re.IGNORECASE)


def _title_key(title) -> str:
    return normalize_text(_GENDER_MARKER.sub(" ", title or ""))


def similar_titles(a: str, b: str) -> bool:
    x, y = _title_key(a), _title_key(b)
    return bool(x and y) and likeness(x, y) >= SIMILAR_LIKENESS
