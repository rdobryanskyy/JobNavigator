"""Company comparison for the Blocklist and for earlier Applications (AC-17, AC-23).

The names in the tables have no accents and use "ae", "oe" and "ue", as `_plain` makes them.
"""
import re
import unicodedata

from backend.apply.domain.text import SIMILAR_LIKENESS, likeness, normalize_text

_DOTTED = re.compile(r"\b(\w)\. ?(?=\w\b)")  # "e.V.", "e. V." and "S.A." are one word each
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ø": "oe", "æ": "ae"})
# EU, EFTA, United Kingdom and USA: German, English and local names
_COUNTRIES = re.compile(r"\b(?:" + "|".join((
    "deutschland|germany|oesterreich|austria|schweiz|switzerland|suisse|svizzera|liechtenstein",
    "frankreich|france|italien|italy|italia|spanien|spain|espana|portugal",
    "niederlande|netherlands|the netherlands|nederland|holland",
    "belgien|belgium|belgique|belgie|luxemburg|luxembourg|irland|ireland",
    "polen|poland|polska|tschechien|czechia|czech republic|tschechische republik|cesko",
    "slowakei|slovakia|slovensko|ungarn|hungary|magyarorszag|slowenien|slovenia|slovenija",
    "kroatien|croatia|hrvatska|rumaenien|romania|bulgarien|bulgaria|griechenland|greece|hellas",
    "zypern|cyprus|malta|estland|estonia|eesti|lettland|latvia|latvija|litauen|lithuania|lietuva",
    "daenemark|denmark|danmark|schweden|sweden|sverige|finnland|finland|suomi",
    "norwegen|norway|norge|island|iceland",
    "vereinigtes koenigreich|united kingdom|grossbritannien|great britain|uk",
    "vereinigte staaten(?: von amerika)?|united states(?: of america)?|usa",
)) + r")\b")
_LONG_FORMS = (
    (re.compile(r"\b(?:ges|gesellschaft) (?:mbh|mit beschraenkter haftung)\b"), "gmbh"),
    (re.compile(r"\bsa rl\b"), "sarl"),
    (re.compile(r"\bsp z ?oo\b"), "spzoo"),
    (re.compile(r"\ba s\b"), "as"),
)
_LEGAL_FORMS = frozenset({
    "gmbh", "gesmbh", "mbh", "ag", "aktiengesellschaft", "se", "kg", "kgaa", "ohg", "gbr", "ug",
    "haftungsbeschraenkt", "ev", "eg", "ek", "partg", "mbb", "partgmbb",
    "co", "company", "inc", "incorporated", "llc", "llp", "lp", "ltd", "limited", "corp",
    "corporation", "plc", "sa", "sas", "sarl", "srl", "spa", "bv", "nv", "ab", "as", "aps", "oy",
    "oyj", "asa", "sro", "kft", "spzoo", "pty", "ulc"})
_LAST_WORDS = _LEGAL_FORMS | {"us"}  # "SAP US": in another place "us" can be a word of the name


def _plain(name: str) -> str:
    """"Müller" and "Mueller" are one name, and "Nestlé" and "Nestle" too."""
    text = normalize_text(_DOTTED.sub(r"\1", unicodedata.normalize("NFC", name or "")))
    decomposed = unicodedata.normalize("NFD", text.translate(_UMLAUTS))
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def company_key(name: str) -> str:
    """The name without country and legal form. "" means an unknown employer."""
    text = _plain(name)
    for pattern, short in _LONG_FORMS:
        text = pattern.sub(short, text)
    words = _COUNTRIES.sub(" ", text).split()
    end = len(words)
    while end and words[end - 1] in _LAST_WORDS:
        end -= 1
    return " ".join(words[:end])


def match_company(a: str, b: str):
    """"exact", "similar" (the Job Seeker must confirm) or None."""
    x, y = company_key(a), company_key(b)
    if not x or not y:
        return None
    if x == y:
        return "exact"
    return "similar" if likeness(x, y) >= SIMILAR_LIKENESS else None
