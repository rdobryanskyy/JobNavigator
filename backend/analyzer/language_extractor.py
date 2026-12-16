"""Extract language requirements from job descriptions.

Looks for CEFR levels (A1-C2) and common German-language descriptors
(fließend, verhandlungssicher, gute Kenntnisse) in job description text.
Stores the result as a dict of ISO 639-1 codes to CEFR levels.
"""
import re

_CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")
_CEFR_RANK = {level: i for i, level in enumerate(_CEFR_ORDER)}

# Language name to ISO 639-1 code
_LANG_CODES = {
    # English names
    "german": "de", "english": "en", "french": "fr", "spanish": "es",
    "italian": "it", "dutch": "nl", "portuguese": "pt", "polish": "pl",
    "czech": "cs", "russian": "ru", "turkish": "tr", "arabic": "ar",
    "chinese": "zh", "japanese": "ja", "korean": "ko", "swedish": "sv",
    "danish": "da", "norwegian": "no", "finnish": "fi", "hungarian": "hu",
    "romanian": "ro", "ukrainian": "uk", "croatian": "hr", "serbian": "sr",
    "slovak": "sk", "slovenian": "sl", "bulgarian": "bg", "greek": "el",
    # German names
    "deutsch": "de", "englisch": "en", "französisch": "fr", "spanisch": "es",
    "italienisch": "it", "niederländisch": "nl", "portugiesisch": "pt",
    "polnisch": "pl", "tschechisch": "cs", "russisch": "ru", "türkisch": "tr",
    "arabisch": "ar", "chinesisch": "zh", "japanisch": "ja", "koreanisch": "ko",
    "schwedisch": "sv", "dänisch": "da", "norwegisch": "no", "finnisch": "fi",
    "ungarisch": "hu", "rumänisch": "ro", "ukrainisch": "uk", "kroatisch": "hr",
    "serbisch": "sr", "slowakisch": "sk", "slowenisch": "sl", "bulgarisch": "bg",
    "griechisch": "el",
}

# Build a combined pattern for all language names (longest first to avoid partial matches)
_LANG_NAMES = sorted(_LANG_CODES.keys(), key=len, reverse=True)
_LANG_PAT = "|".join(re.escape(n) for n in _LANG_NAMES)

# Pattern: "German B2", "Deutsch C1", "English: B2", "German (B2)"
_CEFR_RE = re.compile(
    rf"\b({_LANG_PAT})\b[\s:(\-]*\b([ABC][12])\b",
    re.IGNORECASE,
)

# Kenntnisse patterns: "Deutschkenntnisse", "Englischkenntnisse"
_KENNTNISSE_LANG = {
    "deutsch": "de", "englisch": "en", "französisch": "fr",
    "spanisch": "es", "italienisch": "it",
}
_KENNTNISSE_NAMES = sorted(_KENNTNISSE_LANG.keys(), key=len, reverse=True)
_KENNTNISSE_PAT = "|".join(re.escape(n) for n in _KENNTNISSE_NAMES)

# "Deutschkenntnisse ... B2"
_KENNTNISSE_CEFR_RE = re.compile(
    rf"\b({_KENNTNISSE_PAT})kenntnisse\b[^.{{0,60}}]*\b([ABC][12])\b",
    re.IGNORECASE,
)

# Qualitative descriptors for German proficiency descriptions
# "fließend" / "fliessend" = fluent = C1
_FLIESSEND_RE = re.compile(
    rf"\b(?:flie[ßs]end(?:e|er|es)?)\s+({_KENNTNISSE_PAT})kenntnisse\b"
    rf"|\b(?:flie[ßs]end(?:e|er|es)?)\s+({_LANG_PAT})\b"
    rf"|\b({_KENNTNISSE_PAT})kenntnisse\b[^.]*?\bflie[ßs]end",
    re.IGNORECASE,
)

# "verhandlungssicher" = negotiation-level = C2
_VERHANDLUNG_RE = re.compile(
    rf"\bverhandlungssicher(?:e|er|es)?\s+({_KENNTNISSE_PAT})kenntnisse\b"
    rf"|\b({_KENNTNISSE_PAT})kenntnisse\b[^.]*?\bverhandlungssicher"
    rf"|\bverhandlungssicher(?:e|er|es)?\s+({_LANG_PAT})\b",
    re.IGNORECASE,
)

# "sehr gute Deutschkenntnisse" = very good = B2
_SEHR_GUTE_RE = re.compile(
    rf"\bsehr\s+gut(?:e|er|es)?\s+({_KENNTNISSE_PAT})kenntnisse\b"
    rf"|\bsehr\s+gut(?:e|er|es)?\s+({_LANG_PAT})\b",
    re.IGNORECASE,
)

# "gute Deutschkenntnisse" = good = B1
_GUTE_RE = re.compile(
    rf"\bgut(?:e|er|es)?\s+({_KENNTNISSE_PAT})kenntnisse\b"
    rf"|\bgut(?:e|er|es)?\s+({_LANG_PAT})\b",
    re.IGNORECASE,
)

# "native speaker", "Muttersprache", "muttersprachlich" = C2
_NATIVE_RE = re.compile(
    rf"\b({_LANG_PAT})\b[^.]*?\b(?:native|muttersprac\w+)\b"
    rf"|\b(?:native|muttersprac\w+)\b[^.]*?\b({_LANG_PAT})\b",
    re.IGNORECASE,
)


def cefr_rank(level: str) -> int:
    """Return the numeric rank of a CEFR level (0=A1, 5=C2). Unknown levels return -1."""
    return _CEFR_RANK.get(level.upper(), -1)


def _resolve_code(name: str) -> str | None:
    """Resolve a language name to its ISO 639-1 code."""
    return _LANG_CODES.get(name.lower()) or _KENNTNISSE_LANG.get(name.lower())


def _first_non_none(*groups) -> str | None:
    """Return the first non-None value from regex match groups."""
    for g in groups:
        if g:
            return g
    return None


def _update(result: dict, code: str, level: str) -> None:
    """Set the level for a language code, keeping the highest level seen."""
    level = level.upper()
    if code in result:
        if cefr_rank(level) > cefr_rank(result[code]):
            result[code] = level
    else:
        result[code] = level


def extract_languages(text: str | None) -> dict:
    """Extract language requirements from job description text.

    Returns a dict of ISO 639-1 language codes to CEFR levels.
    Example: {"de": "B2", "en": "C1"}
    """
    if not text:
        return {}

    result: dict[str, str] = {}

    # 1. Explicit CEFR levels: "German B2", "Englisch C1"
    for m in _CEFR_RE.finditer(text):
        code = _resolve_code(m.group(1))
        if code:
            _update(result, code, m.group(2))

    # 2. Kenntnisse + CEFR: "Deutschkenntnisse ... B2"
    for m in _KENNTNISSE_CEFR_RE.finditer(text):
        code = _KENNTNISSE_LANG.get(m.group(1).lower())
        if code:
            _update(result, code, m.group(2))

    # 3. Verhandlungssicher = C2
    for m in _VERHANDLUNG_RE.finditer(text):
        name = _first_non_none(m.group(1), m.group(2), m.group(3))
        code = _resolve_code(name) if name else None
        if code:
            _update(result, code, "C2")

    # 4. Fließend = C1
    for m in _FLIESSEND_RE.finditer(text):
        name = _first_non_none(m.group(1), m.group(2), m.group(3))
        code = _resolve_code(name) if name else None
        if code:
            _update(result, code, "C1")

    # 5. Sehr gute = B2
    for m in _SEHR_GUTE_RE.finditer(text):
        name = _first_non_none(m.group(1), m.group(2))
        code = _resolve_code(name) if name else None
        if code:
            _update(result, code, "B2")

    # 6. Gute = B1 (must come after sehr gute to avoid overlap)
    for m in _GUTE_RE.finditer(text):
        name = _first_non_none(m.group(1), m.group(2))
        code = _resolve_code(name) if name else None
        if code:
            _update(result, code, "B1")

    # 7. Native / Muttersprache = C2
    for m in _NATIVE_RE.finditer(text):
        name = _first_non_none(m.group(1), m.group(2))
        code = _resolve_code(name) if name else None
        if code:
            _update(result, code, "C2")

    return result


def language_match(user_levels: dict, job_requirements: dict) -> dict:
    """Compare user's language levels against job requirements.

    Returns a dict keyed by language code, each value is:
      {"met": bool, "gap": int, "user": str, "required": str}
    gap is the number of CEFR steps the user is below the requirement (0 if met).
    """
    result = {}
    for lang, required in job_requirements.items():
        user_level = user_levels.get(lang, "A0")
        user_rank = cefr_rank(user_level) if user_level != "A0" else -1
        req_rank = cefr_rank(required)
        met = user_rank >= req_rank
        gap = max(0, req_rank - user_rank) if not met else 0
        result[lang] = {
            "met": met,
            "gap": gap,
            "user": user_level,
            "required": required,
        }
    return result


def apply_languages_to_job(job) -> None:
    """Extract language requirements from job.description and set job.lang_requirements."""
    if not getattr(job, "description", None):
        return
    langs = extract_languages(job.description)
    if langs:
        job.lang_requirements = langs
