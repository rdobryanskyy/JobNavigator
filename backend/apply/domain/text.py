"""One normalization of vacancy, question and consent text (AC-05).

Layout, spaces, letter case, punctuation, the publication date and the job number do not count.
All other words and numbers count.
"""
import difflib
import hashlib
import html
import re
import unicodedata

# Two names or titles this much alike are similar (AC-17, AC-23).
SIMILAR_LIKENESS = 0.8

# A real tag only, so that "a < b" in plain text stays.
_TAG = re.compile(r"</?[a-z!][^<>]*>")
_MONTH = r"(?:jan|feb|mar|mär|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez)[^\W\d_]*\.?"
_DATE = (r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}[./] ?\d{1,2}[./] ?\d{2,4}"
         rf"|\d{{1,2}}\.? {_MONTH} \d{{4}}|{_MONTH} \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}})")
_RELATIVE_DATE = (r"(?:(?:today|yesterday|heute|gestern|just now)\b"
                  r"|(?:\d+\+?|an?|one) (?:hour|day|week|month)s? ago\b"
                  r"|vor (?:\d+|einem|einer) (?:stunde|tag|woche|monat)(?:en|n)?\b)")
# A date or a number goes only with its label: a start date, pay and years of experience count.
# The label patterns run on text with single spaces. They have no open repeat next to another
# one, so long external text cannot make them slow.
_PUBLICATION_DATE = re.compile(
    r"\b(?:veröffentlicht(?: am)?|veröffentlichung(?:sdatum)?|erschienen(?: am)?"
    r"|online (?:seit|since)|date posted|posting date|publication date|(?:posted|published)(?: on)?)"
    rf" ?:? ?(?:{_DATE}|{_RELATIVE_DATE})")
_JOB_NUMBER = re.compile(
    r"\b(?:(?:(?:job|stellen|vacancy|posting|req|requisition)[ -]?(?:id|nr|no|number|nummer)"
    r"|ref[ .-]{0,2}(?:nr|no|id)|referenz[ -]?(?:nr|nummer|code|id)"
    r"|reference[ -]?(?:number|no|id|code)|kennziffer)\b"
    r"|(?:referenz|req)(?= ?[:#]))"
    r"(?:(?<=nr)\.|(?<=no)\.)? ?[:#(-]{0,2} ?(?P<number>\w+(?:[-./]\w+)*)")
_LETTER_PARTS_AT_END = re.compile(r"(?:[-./][^\W\d]+)+$")
# A word with what makes it another word: ".net", "c++", "c#".
_WORD = re.compile(r"(?:(?<!\w)\.)?\w+[+#]*")


def _without_job_number(match: re.Match) -> str:
    """Remove the label and the number, but keep words that follow it: "12345/Java"."""
    number = match["number"]
    words = _LETTER_PARTS_AT_END.search(number)
    code = number[:words.start()] if words else number
    return " " + number[len(code):] if re.search(r"\d{3}", code) else match[0]


def normalize_text(value: str) -> str:
    """The words of `value` that count, lower-case, with one space between them."""
    plain = _TAG.sub(" ", html.unescape(value or "").lower())
    plain = unicodedata.normalize("NFKC", plain).casefold()
    # Soft hyphens and zero-width characters must not split a word.
    plain = "".join(c for c in plain if unicodedata.category(c) != "Cf")
    plain = " ".join(plain.split())
    plain = _JOB_NUMBER.sub(_without_job_number, _PUBLICATION_DATE.sub(" ", plain))
    return " ".join(_WORD.findall(plain))


def text_hash(value: str) -> str:
    """SHA-256 hex of the normalized text."""
    return hashlib.sha256(normalize_text(value).encode()).hexdigest()


def text_changes(old: str, new: str) -> list:
    """The changed word runs for the screen, as {"before", "after"}. [] if no change counts."""
    a, b = normalize_text(old).split(), normalize_text(new).split()
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [{"before": " ".join(a[i1:i2]), "after": " ".join(b[j1:j2])}
            for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal"]


def likeness(a: str, b: str) -> float:
    """Likeness of two short names from 0 to 1. The order of the two does not matter."""
    return max(difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()
               for x, y in ((a, b), (b, a)))
