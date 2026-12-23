"""The fixed sentences that a CV field supports, in German and English (AC-02, ADR-0008).

Each form names all its words. A word that is not in the form makes the claim a different
sentence, and it has no source. Add a form only if no wrong claim can have the same words.
The texts are in the form of `fact_tokens.render`: "#5" is a number, "@org" is the company.
"""
import re
from dataclasses import dataclass, field
from datetime import date

from backend.apply.domain import fact_tokens as ft

_DATE = r"(?:@d:[\d-]+|#(?:19|20)\d\d)"
_ART = r"(?:(?:a|an|the|ein|eine|einen) )?"

# ── Years of experience ──────────────────────────────────────────────────────

_TOPIC_WORD = (r"(?!(?:professional\w*|beruflich\w*|commercial|total|insgesamt|with|mit|my|our|their|his|her|mein|unser|ihr"
               r"|while|waehrend|about|the|and|und|for|fuer|in|of|ago|experience"
               r"|erfahrung)\b|[#@])\S+")
_TOPIC = rf"(?P<topic>{_TOPIC_WORD}(?: {_TOPIC_WORD}){{0,2}})"
_YEARS = rf"#(?P<number>\S+) (?P<unit>year|month) (?:of )?{_TOPIC}"
_YEARS_CLAIM = re.compile(
    rf"(?:i have|ich habe) {_YEARS} (?:experience|erfahrung)"
    rf"|(?:i have|ich habe) #(?P<number2>\S+) (?P<unit2>year|month) (?:of )?"
    rf"(?:experience (?:with|in)|erfahrung (?:mit|in)) {_TOPIC.replace('topic', 'topic2')}")
_YEARS_CLAUSE = re.compile(
    rf"(?:(?:i have|ich habe) )?(?:{_YEARS}(?: (?:experience|erfahrung))?"
    rf"|#(?P<number2>\S+) (?P<unit2>year|month) (?:of )?"
    rf"(?:experience (?:with|in)|erfahrung (?:mit|in)) {_TOPIC.replace('topic', 'topic2')})")
_YEARS_ITEM = re.compile(rf"{_TOPIC} #(?P<number>\S+) (?P<unit>year|month)")
# The only other clause that a sentence with years can have
_KNOWLEDGE_CLAUSE = re.compile(
    rf"(?:knowledge of|experience (?:with|in)|kenntnissen? in|erfahrung (?:mit|in)) {_TOPIC}")
_CLAUSE = re.compile(r", | (?:and|und|sowie|as well as) ")
_UNREAD = re.compile(r"[^\w\s.,'’+#-]")   # "/", "&", "(", ":" and others can change the meaning
_MAX_SENTENCE = 300
# A closed list of singular titles. Another word can be a verb: "Coach developers with ..."
_ROLE_WITH = re.compile(
    r"(?:(?:senior|junior|experienced|erfahrener?|technical|it|full|stack|fullstack|backend"
    r"|frontend|software|web|mobile|cloud|data|devops|python|java|lead|project|product|support"
    r"|system)[ -]){0,3}"
    r"(?:developer|engineer|manager|scientist|projektleiter|projektleiterin|fachinformatiker|architect|consultant|administrator|analyst|lead"
    r"|(?:software|web|backend|frontend)?(?:entwickler|entwicklerin|ingenieur|ingenieurin"
    r"|architekt|architektin)|berater|beraterin) (?:with|mit) ")


def _fact(match) -> tuple:
    return (match["number"] or match["number2"], match["unit"] or match["unit2"],
            match["topic"] or match["topic2"])


def _years_claim(claim: str) -> tuple | None:
    match = _YEARS_CLAIM.fullmatch(claim)
    if not match:
        return None
    return _fact(match)


@dataclass(frozen=True)
class Years:
    """(number, unit, topic) facts."""
    facts: frozenset

    def supports(self, claim: str, _text: str = "") -> bool:
        return _years_claim(claim) in self.facts


def years_in_text(sentence: str, with_role: bool = False) -> Years:
    """The years of one sentence. A clause that is not known stops the full sentence."""
    text = " ".join(ft.fold(sentence).split())
    nothing = Years(frozenset())
    if len(text) > _MAX_SENTENCE or _UNREAD.search(text) or ft.is_hedged(ft.render(text)):
        return nothing
    if with_role:
        text = _ROLE_WITH.sub("", text, 1) if _ROLE_WITH.match(text) else text
    facts = set()
    for clause in map(ft.render, _CLAUSE.split(text)):
        match = _YEARS_CLAUSE.fullmatch(clause)
        if match:
            facts.add(_fact(match))
        elif not (facts and _KNOWLEDGE_CLAUSE.fullmatch(clause)):
            return nothing
    return Years(frozenset(facts))


# ── Skills and languages ─────────────────────────────────────────────────────

_ITEM_MARK = re.compile(r"[,;|•·\n()]| / ")
_VERSION = re.compile(r"[^\W\d_][^ ]*(?: [^\W\d_][^ ]*){0,2} #(?!(?:19|20)\d\d$)[\d.]+")   # "java #17"
_LIST_END = re.compile(r", (?:and |und )?| (?:and|und) ")
_SKILLS_CLAIMS = (
    re.compile(r"(?:i (?:use|used|have used|know)|ich (?:nutze|verwende|kenne)"
               r"|my skills are|meine kenntnisse sind"
               r"|i have (?:experience|skills) (?:with|in)"
               r"|ich habe (?:erfahrung|kenntnisse) (?:mit|in)) (?P<list>.+)"),
    re.compile(r"(?:i have|ich habe) (?P<list>.+?)[ -](?:experience|erfahrung|kenntnisse)"))
_CERTIFICATE = re.compile(r"\b(?:certified|certificate|zertifizierter?|zertifikat)\b")
# "Working knowledge of Docker", "Grundlagen in SAP", "Anfaengerkenntnisse"
_QUALIFIER = re.compile(
    r"\b(?:in|of|with|for|at|to|mit|von|fuer|zu|bei|knowledge|kenntnisse|erste|first|novice"
    r"|angestrebt|ongoing|offen|schulung)\b|grundlagen|anfaenger|vorbereitung|grundkennt")
_CERTIFICATE_CLAIM = re.compile(
    rf"(?:i am|ich bin|i hold|i have|ich habe) {_ART}(?P<item>.+)")
# An unknown group name can be a goal or an interest ("Wishlist"), so its items are no source.
_GROUP_WORDS = frozenset(
    "and und languages language programming scripting tools tool tooling technologies technology "
    "tech stack frameworks framework libraries library cloud databases database data devops "
    "infrastructure platforms platform methods methodologies methodology backend frontend web "
    "mobile testing security systems system software development engineering skills technical "
    "core key hard soft competencies expertise certifications certificates operations monitoring "
    "sprachen sprache programmiersprachen programmierung werkzeuge technologien bibliotheken "
    "datenbanken datenbank plattformen methoden systeme entwicklung kenntnisse fachkenntnisse "
    "kernkompetenzen kompetenzen zertifikate zertifizierungen sicherheit betrieb".split())

_NUMBER = re.compile(r"(?:^| )[#@]")   # "c#" has no number
_CEFR = ("a1", "a2", "b1", "b2", "c1", "c2")
_LEVELS = frozenset(_CEFR) | {
    "native", "native speaker", "fluent", "muttersprache", "fliessend", "verhandlungssicher"}
_SPEAKS = _LEVELS - {"a1", "a2"}
_LEVEL = r"(?P<level>" + "|".join(sorted(_LEVELS, key=len, reverse=True)) + ")"
_LEVEL_ITEM = re.compile(rf"(?P<language>[^\W\d_]+) {_LEVEL}")
_LEVEL_CLAIM = re.compile(
    rf"my (?P<a>[^\W\d_]+) level is {_LEVEL}"
    rf"|mein (?P<b>[^\W\d_]+) ist auf (?:dem )?niveau {_LEVEL.replace('level', 'level_b')}"
    rf"|(?:i speak|ich spreche) (?P<c>[^\W\d_]+)"
    rf"(?: (?:at (?:level )?|auf (?:dem )?niveau )?{_LEVEL.replace('level', 'level_c')})?")


def _level_fits(claim: str, levels: dict) -> bool:
    """`levels`: language -> level."""
    match = _LEVEL_CLAIM.fullmatch(claim)
    if not match:
        return False
    known = levels.get(match["a"] or match["b"] or match["c"])
    level = match["level"] or match["level_b"] or match["level_c"]
    return known is not None and (known == level if level else known in _SPEAKS)


def _known_group(name: str) -> bool:
    words = set(re.findall(r"\w+", ft.fold(name)))
    return bool(words) and words <= _GROUP_WORDS


def _split_line(line: str) -> list:
    """The items between the separators. A separator in brackets does not count."""
    items, start, depth = [], 0, 0
    for mark in _ITEM_MARK.finditer(line):
        if mark[0] == "(":
            depth += 1
        elif mark[0] == ")":
            depth = max(depth - 1, 0)
        elif depth == 0:
            items.append(line[start:mark.start()])
            start = mark.end()
    return [item for item in (*items, line[start:]) if item.strip()]


def _is_clear(item: str, is_alone: bool) -> bool:
    text = ft.render(item)
    if ":" in item or ft.is_hedged(text) or _QUALIFIER.search(text):
        return False
    if _CERTIFICATE.search(text) and not is_alone:   # "..., exam booked"
        return False
    return not _NUMBER.search(text) or any(
        form.fullmatch(text) for form in (_YEARS_ITEM, _LEVEL_ITEM, _VERSION))


def _split_items(value) -> list:
    """The skill items. One item that is not clear stops all items of its string."""
    if isinstance(value, str):
        items = _split_line(value)
        return items if all(_is_clear(item, len(items) == 1) for item in items) else []
    if isinstance(value, list):   # each element is one item: "Rust, basics" is not two skills
        return [item for part in value if isinstance(part, str)
                for item in (_split_items(part) if len(_split_line(part)) == 1 else [])]
    if isinstance(value, dict):
        return [item for name, part in value.items() if _known_group(str(name))
                for item in _split_items(part)]
    return []


@dataclass(frozen=True)
class Items:
    """Skills. One item is one fact, and only items with no number and no level make a list."""
    texts: tuple = ()
    plain: frozenset = frozenset()
    years: Years = Years(frozenset())
    levels: dict = field(default_factory=dict)

    @classmethod
    def of(cls, value, skills: bool = True) -> "Items":
        """`skills=False`: a language or a certificate, which is no skill."""
        texts = tuple(t for t in (ft.render(item) for item in _split_items(value)) if t)
        years = [m for m in map(_YEARS_ITEM.fullmatch, texts) if m and skills]
        levels = [m for m in map(_LEVEL_ITEM.fullmatch, texts) if m]
        plain = frozenset(
            t for t in texts if skills and not _NUMBER.search(t) and not _CERTIFICATE.search(t)
            and not any(w in ft.LEVELS or ft.ROLE.fullmatch(w) for w in t.split()))
        return cls(texts, plain,
                   Years(frozenset((m["number"], m["unit"], m["topic"]) for m in years)),
                   {m["language"]: m["level"] for m in levels})

    def supports(self, claim: str, text: str) -> bool:
        return (self.years.supports(claim) or _level_fits(claim, self.levels)
                or self._has_certificate(claim) or self._has_all(text))

    def _has_certificate(self, claim: str) -> bool:
        match = _CERTIFICATE_CLAIM.fullmatch(claim)
        return bool(match and match["item"] in self.texts and _CERTIFICATE.search(match["item"]))

    def _has_all(self, text: str) -> bool:
        plain = " ".join(ft.fold(text).split()).rstrip(".! ")
        for form in _SKILLS_CLAIMS:
            match = form.fullmatch(plain)
            if match:
                parts = [ft.render(part) for part in _LIST_END.split(match["list"])]
                if parts and all(part in self.plain for part in parts):
                    return True
        return False


# ── Employment, degree and language entries ──────────────────────────────────

_NOW = re.compile(r" (?:currently|now|derzeit|aktuell|momentan)(?= )")
_SINCE = re.compile(rf" (?:since|seit(?: dem)?) (?P<start>{_DATE})(?= )")
_RANGE = re.compile(rf" (?:from|von) (?P<start>{_DATE}) (?:to|until|till|bis) (?P<end>{_DATE})(?= )")
_IN = re.compile(rf" (?:in|im) (?P<start>{_DATE})(?= )")
_AT_ORG = re.compile(r" (?:at|for|bei|bei der|bei dem) @(?:org|short)(?= )")
_JOINED = re.compile(r" i joined @(?:org|short)(?= )")
_AS_TITLE = re.compile(rf" (?:(?:as|als) )?{_ART}@title(?= )")
_DEGREE = re.compile(
    rf"(?:i (?:hold|have)|ich habe) {_ART}@degree"
    r"(?: (?:from|at|von|von der|an der) (?:the )?@school)?")


def _bag(*sentences: str) -> frozenset:
    """The word order can change ("Seit 2021 arbeite ich"), the words cannot."""
    return frozenset(tuple(sorted(sentence.split())) for sentence in sentences)


_PRESENT = _bag("i work", "i am", "i have been", "i have been working", "ich arbeite", "ich bin")
_PAST = _bag("i worked", "i have worked", "i was", "ich arbeitete", "ich habe gearbeitet", "ich war")
_KNOWN_FIELDS = frozenset(
    "company title location date description bullets suggested_bullets school degree language "
    "level url dates years year".split())
_DATE_FIELDS = ("date", "dates", "years", "year")
_LISTS = frozenset({"bullets", "suggested_bullets"})
_NOT_IN_DEGREE = ("description", "bullets", "level", "title")   # each can say "not completed"
_PLACES = ("school", "location", "degree")


def _as_date(token: str) -> tuple:
    if token.startswith("#"):
        return int(token[1:]), 0, 0
    year, month, day = token.removeprefix("@d:").split("-")
    return int(year), int(month), int(day)


def _date_fits(token: str, known: tuple | None) -> bool:
    """A less exact date is correct. A more exact date is invented."""
    if known is None:
        return False
    return all(asked in (0, stored) for asked, stored in zip(_as_date(token), known))


@dataclass(frozen=True)
class Entry:
    """One entry with fields: a job, an education or a language."""
    names: tuple = ()
    employer: bool = False
    start: tuple | None = None
    end: tuple | None = None
    is_open: bool = False
    completed: bool = False
    levels: dict = field(default_factory=dict)

    @classmethod
    def of(cls, section: str, item: dict, today: date) -> "Entry":
        values = {k: v for k, v in item.items() if isinstance(v, str) and v.strip()}
        names = _names(values)
        given = [item[key] for key in _DATE_FIELDS if item.get(key)]
        dates = _dates(given[0] if given else "") if len(given) < 2 else None
        start, end, is_open = dates or (None, None, False)
        now = (today.year, today.month, today.day)
        clear = dates is not None and _has_known_fields(item) and max(start or now, end or now) <= now
        level = ft.render(values.get("level", ""))
        levels = ({ft.render(values["language"]): level}
                  if "language" in values and level in _LEVELS and clear else {})
        done = (clear and not is_open and (end is None or end[0] < today.year)
                and not any(item.get(key) for key in _NOT_IN_DEGREE)
                and not any(_has_date(values.get(key, "")) for key in _PLACES))
        return cls(names, section == "experience" and "company" in values and clear,
                   start, end, is_open,
                   section == "education" and "degree" in values and done, levels)

    def supports(self, claim: str, _text: str = "") -> bool:
        if self.employer and self._employment(claim):
            return True
        if self.completed and _DEGREE.fullmatch(claim):
            return True
        return _level_fits(claim, self.levels)

    def _employment(self, claim: str) -> bool:
        """Take each known part out of the claim one time. Only a verb form can stay."""
        text = f" {claim} "
        joined = _JOINED.search(text)
        if joined:
            started = _IN.search(text)
            rest = _IN.sub("", _JOINED.sub("", text, 1), 1).strip()
            return not rest and (started is None or _date_fits(started["start"], self.start))
        text, now = _NOW.subn("", text, 1)
        since, period = _SINCE.search(text), _RANGE.search(text)
        text = _RANGE.sub("", _SINCE.sub("", text, 1), 1)
        text, places = _AT_ORG.subn("", text, 1)
        text, titles = _AS_TITLE.subn("", text, 1)
        words = tuple(sorted(text.split()))
        if not (places or titles) or words not in _PRESENT | _PAST:
            return False
        if (words in _PRESENT or now or since) and not self.is_open:
            return False
        if since and not _date_fits(since["start"], self.start):
            return False
        return period is None or (_date_fits(period["start"], self.start)
                                  and _date_fits(period["end"], self.end))


def _names(values: dict) -> tuple:
    """(names as pieces, mark). The name without legal form has its own mark."""
    org = ft.org_names(values.get("company", ""))
    return tuple((tuple(tuple(n) for n in found), mark) for mark, found in (
        ("@title", [ft.pieces(values.get("title", ""))]),
        ("@org", org[:1]),
        ("@short", org[1:]),
        ("@degree", [ft.pieces(values.get("degree", ""))]),
        ("@school", [ft.pieces(values.get("school", ""))]),
    ) if any(found))


def _has_date(text: str) -> bool:
    """An import can put the date into the school or the location."""
    return any(kind in ("number", "date") or value in ft.OPEN for kind, value in ft.pieces(text))


def _has_known_fields(item: dict) -> bool:
    """An unknown field, a wrong type or a hedge can change the meaning of the entry."""
    used = {key: value for key, value in item.items() if value}
    if not set(used) <= _KNOWN_FIELDS:
        return False
    if not all(isinstance(value, list if key in _LISTS else str) for key, value in used.items()):
        return False
    return not any(ft.is_hedged(ft.render(used.get(key, "")))
                   for key in ("description", "level", "school", "location"))


def _dates(text) -> tuple | None:
    """(start, end, open). None: the field has a part that is not clear, for example "2024 -"."""
    if not isinstance(text, str):
        return None
    found = ft.pieces(text)
    if not found:
        return None if text.strip() else (None, None, False)
    dates = []
    for kind, value in found:
        if kind == "date":
            dates.append(tuple(int(part) for part in value))
        elif kind == "number" and re.fullmatch(r"(?:19|20)\d\d", value):
            dates.append((int(value), 0, 0))
        elif kind != "dash" and value not in ft.DATE_WORDS:
            return None
    has_open_word = any(value in ft.OPEN for _, value in found)
    if len(dates) == 1 and has_open_word:
        return dates[0], None, True
    if len(dates) == 1 and len(found) == 1:
        return None, dates[0], False
    is_range = any(kind == "dash" or value in ft.END for kind, value in found)
    if len(dates) == 2 and is_range and not has_open_word and dates[0][:1] <= dates[1][:1]:
        return dates[0], dates[1], False
    return None
