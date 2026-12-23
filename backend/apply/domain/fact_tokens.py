"""Words and pieces for the source check of facts (AC-02, ADR-0008).

A text becomes a list of pieces. A number, a date and an unknown sign are pieces too.
All words in the tables are in the folded form: lower-case, "ae" for "ä", no accents.
"""
import re
import unicodedata

from backend.apply.domain.companies import _LEGAL_FORMS, _UMLAUTS

_PIECE = re.compile(
    r"(?<!\d)(?:(?P<day>\d{1,2})\.)?(?P<month>\d{1,2})[./](?P<year>(?:19|20)\d\d)(?!\d)"
    r"|(?<!\d)(?P<iso_year>(?:19|20)\d\d)[-/](?P<iso_month>\d{1,2})"
    r"(?:-(?P<iso_day>\d{1,2}))?(?!\d)"
    r"|(?P<number>\d+(?:[.,]\d+)*)(?:(?P<k>k)(?![^\W_])|(?![^\W_]))"
    r"|(?P<word>(?:(?<!\w)\.)?[^\W_]+(?:\.[^\W_]+)*[+#]*)"
    r"|(?P<dash>(?<=[\s\d(])-|^-|[–—])"
    # each other character that is not usual punctuation
    r"|(?P<sign>[^\s\w.,;:!?'\"()\[\]{}/|&*•·„“”‘’‚«»\-–—])")


def _words(text: str) -> frozenset:
    return frozenset(text.split())


_SAME = {word: key for key, words in {
    "year": "years jahr jahre jahren", "month": "months monat monate monaten",
    "%": "percent prozent", "eur": "€ euro euros", "usd": "$",
    "developer": "developers entwickler entwicklern", "customer": "customers kunde kunden",
    "api": "apis", "service": "services", "tool": "tools", "order": "orders",
    "deployment": "deployments", "built": "gebaut", "led": "geleitet",
    "german": "deutsch", "english": "englisch", "time": "zeit",
}.items() for word in words.split()}
_NUMBER_WORDS = {word: str(n) for n, words in enumerate((
    "one eins", "two zwei", "three drei", "four vier", "five fuenf", "six sechs", "seven sieben",
    "eight acht", "nine neun", "ten zehn", "eleven elf", "twelve zwoelf"), 1)
    for word in words.split()}
_ARTICLES = _words("a an ein eine einem einen einer")
_FACTORS = {"thousand": 1000, "tausend": 1000, "million": 10**6, "millionen": 10**6,
            "mio": 10**6, "billion": 10**9, "milliarden": 10**9}
_MONTHS = {word: n for n, words in enumerate((
    "january januar jan", "february februar feb", "march maerz mar", "april apr", "may mai",
    "june juni jun", "july juli jul", "august aug", "september sep sept",
    "october oktober oct okt", "november nov", "december dezember dec dez"), 1)
    for word in words.split()}
_START = _words("since seit from von ab")
END = _words("to bis until till")
OPEN = _words("present heute now current today ongoing since seit")
# A text with one of these words supports only the same text. "t" is the rest of "couldn't".
HEDGES = _words(
    "but aber however jedoch t no not without never none cannot nothing neither nor lack lacking "
    "little hardly barely "
    "kein keine keinen keinem keiner keines nicht nie ohne weder noch kaum nur rande fehlt fehlen "
    "fehlende mangelnd abgebrochen incomplete progress pending expected voraussichtlich dropped "
    "rejected failed tried trying hoped would could should almost nearly less fewer under knapp "
    "weniger unter fast beinahe learn learning lerne lernen exploring gaining curious interest "
    "interested want wish plan planned planning moechte basic basics grundkenntnisse beginner "
    "anfaenger familiar exposure attended evaluated geplant aspiring seeking theory theoretical "
    "theorie hobby only expired abgelaufen declined abgelehnt left discontinued outstanding "
    "exmatrikuliert withdrawn semester semesters training course kurs former formerly")
_NOT_HEDGES = re.compile(
    r"\b(?:machine|deep|reinforcement|transfer|scikit|e) learn(?:ing)?\b")
_BIDI = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_RAISED = re.compile("[\u00b2\u00b3\u00b9\u2070-\u209c]")   # "10\u2076" is not "106"
_PERCENT = re.compile(r"\s*(?:%|percent|prozent)")
# Verbs that the Job Seeker does. Not "awarded", "trained" or "hired": they can be passive.
PAST_VERBS = _words(
    "built developed led reduced processed supported automated maintained saved created designed "
    "implemented managed migrated wrote deployed improved optimized delivered operated used "
    "configured tested integrated launched introduced refactored increased cut mentored worked "
    "administered monitored analyzed secured released ran drove established resolved evaluated "
    "attended changed moved coordinated planned documented reviewed owned handled conducted "
    "organized replaced supervised redesigned streamlined optimised analysed")
PARTICIPLES = _words(
    "gebaut entwickelt geleitet reduziert gesenkt verarbeitet betreut automatisiert gewartet "
    "gespart erstellt entworfen implementiert verwaltet migriert geschrieben verbessert "
    "optimiert geliefert betrieben konfiguriert getestet integriert eingefuehrt erhoeht "
    "analysiert gearbeitet genutzt eingesetzt verwendet koordiniert dokumentiert "
    "durchgefuehrt umgesetzt unterstuetzt aufgebaut programmiert eingerichtet gepflegt uebernommen")
ROLE = re.compile(
    r"head|lead|leader|senior|junior|deputy|assistant|associate|trainee|intern|chief|principal|"
    r"director|president|vp|cto|ceo|cio|founder|owner|officer|consultant|specialist|expert|"
    r"analyst|administrator|master|\w*leiter\w*|\w*leitung|\w*chef|\w*manager\w*|\w*developer|"
    r"\w*engineer|\w*ingenieur\w*|\w*architect\w*|\w*architekt\w*|stellvertret\w*|teamlead\w*|"
    r"\w*berater\w*|praktikant\w*|werkstudent\w*")
LEVELS = _words(
    "a1 a2 b1 b2 c1 c2 native fluent muttersprache muttersprachlich fliessend verhandlungssicher "
    "advanced proficient professional speaker level niveau")
DATE_WORDS = OPEN | _START | END | frozenset(_MONTHS)


def fold(text: str) -> str:
    """NFKC, lower-case, no accents, and no invisible characters that split a word."""
    raised = _RAISED.sub(lambda m: "^" + m[0], text or "")
    plain = unicodedata.normalize("NFKC", raised).casefold().translate(_UMLAUTS)
    return "".join(c for c in unicodedata.normalize("NFD", plain)
                   if unicodedata.category(c) not in ("Mn", "Cf"))


def _number(text: str, factor: int = 1, percent: bool = False) -> str:
    """"1.000", "1,000" and "1k" are one number. "1,5" is a decimal number.

    "1.250" and "3.1.1" can have two meanings, so they keep their notation.
    """
    signs, groups = re.findall(r"[.,]", text), re.split(r"[.,]", text)
    grouped = all(len(group) == 3 for group in groups[1:]) and len(set(signs)) <= 1
    thousands = grouped and (len(signs) != 1 or (groups[1] == "000" and not percent))
    decimal = bool(signs) and len(groups[-1]) != 3 and (
        len(signs) == 1 or (all(len(group) == 3 for group in groups[1:-1])
                            and len(set(signs[:-1])) == 1 and signs[-1] != signs[0]))
    if not signs or thousands:
        value = "".join(groups)
    elif decimal:
        value = "".join(groups[:-1]) + "." + groups[-1]
    else:
        return text if factor == 1 else f"{text}k"
    return value if factor == 1 or len(value) > 15 else f"{float(value) * factor:.15g}"


def _date(match) -> tuple:
    """(year, month, day). 0 means that the text does not give this part."""
    year = match["year"] or match["iso_year"]
    month = match["month"] or match["iso_month"]
    return year, int(month), int(match["day"] or match["iso_day"] or 0)


def pieces(text: str) -> list:
    """(kind, value) pairs: "word", "number", "date" and "dash"."""
    found = []
    folded = fold(text)
    for match in _PIECE.finditer(folded):
        kind, value = match.lastgroup, match[0]
        if match["year"] or match["iso_year"]:
            year, month, day = _date(match)
            real = 1 <= month <= 12 and day <= 31
            found.append(("date", (year, month, day)) if real else ("number", value))
        elif match["number"]:
            percent = bool(_PERCENT.match(folded, match.end()))
            found.append(("number", _number(match["number"], 1000 if match["k"] else 1, percent)))
        elif kind == "dash":
            found.append(("dash", "-"))
        elif value in _FACTORS and found and found[-1][0] == "number" \
                and re.fullmatch(r"\d+(?:\.\d{1,2})?", found[-1][1]):
            found[-1] = ("number", _number(found[-1][1], _FACTORS[value]))
        elif value in _NUMBER_WORDS:
            found.append(("number", _NUMBER_WORDS[value]))
        else:
            found.append(("word", _SAME.get(value, value)))
    return _join(found)


def _is_day(piece: tuple) -> bool:
    return piece[0] == "number" and piece[1].isdigit() and 0 < int(piece[1][:3]) <= 31


def _month_date(joined: list, year: str) -> None:
    """Replace "15 März" or "March 15" at the end of `joined` with a date with this year."""
    day = 0
    if _is_day(joined[-1]) and len(joined) > 1 and joined[-2][1] in _MONTHS:
        day = int(joined.pop()[1])
    month = _MONTHS[joined.pop()[1]]
    if not day and joined and _is_day(joined[-1]):
        day = int(joined.pop()[1])
    joined.append(("date", (year, month, day)))


def _join(found: list) -> list:
    """Make one piece of "März 2021", of "3 - 5" and of "ein Jahr"."""
    joined = []
    for kind, value in found:
        last = joined[-1] if joined else (None, None)
        is_year = kind == "number" and re.fullmatch(r"(?:19|20)\d\d", value)
        month_first = len(joined) > 1 and _is_day(last) and joined[-2][1] in _MONTHS
        if is_year and (last[1] in _MONTHS or month_first):
            _month_date(joined, value)
        elif kind == "number" and last[0] == "dash" and len(joined) > 1 \
                and joined[-2][0] == "number" and not is_year:
            joined[-2:] = [("number", f"{joined[-2][1]}-{value}")]
        elif kind == "word" and value in ("year", "month") and last[1] in _ARTICLES:
            joined[-1:] = [("number", "1"), (kind, value)]
        else:
            joined.append((kind, value))
    return joined


def as_one(found: list, names: list, mark: str) -> list:
    """Make one piece of a full name or title, so that a part of it is not enough."""
    result, i = [], 0
    while i < len(found):
        size = next((len(n) for n in names if found[i:i + len(n)] == n), 0)
        result.append(("word", mark) if size else found[i])
        i += size or 1
    return result


def org_names(org: str) -> list:
    """The full name, and the name without the legal form at the end if it is different."""
    full = pieces(org)
    end = len(full)
    while end and full[end - 1][1] in _LEGAL_FORMS:
        end -= 1
    return [name for name in (full, full[:end] if end != len(full) else []) if name]


def is_hedged(rendered: str) -> bool:
    return bool(set(_NOT_HEDGES.sub(" ", rendered).split()) & HEDGES)


def hides_text(text: str) -> bool:
    """True if the reader sees the characters in a different order."""
    return bool(_BIDI.search(text))


def render(text: str, names: tuple = ()) -> str:
    """The pieces with one space between them: "#5" for a number, "@d:2021-3-0" for a date.

    `names`: (names as pieces, mark). A full name becomes its mark, for example "@org".
    """
    found = pieces(text)
    for name, mark in names:
        found = as_one(found, [list(n) for n in name], mark)
    marks = {"number": "#{}", "date": "@d:{0[0]}-{0[1]}-{0[2]}"}
    return " ".join(marks.get(kind, "{}").format(value) for kind, value in found)
