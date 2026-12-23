"""Code finds the source of each fact about the Job Seeker (AC-02, AC-13, ADR-0008).

The check is a closed grammar and does not try to understand free text. A claim has a source
only in two cases:
1. It repeats one full sentence of the Master CV or of a confirmed fact. The subject ("I"), the
   company of the entry and the position of the last part can be different.
2. It is one of the fixed sentences of `domain/fact_forms.py`, filled from the CV fields.
Each other claim has no source, and the Job Seeker confirms or removes it. The reference of the
model and the job text do not count.
"""
import hashlib
import re
from dataclasses import dataclass
from datetime import date

from backend.apply.domain import fact_forms as forms
from backend.apply.domain.fact_tokens import PARTICIPLES, PAST_VERBS, ROLE, fold, hides_text, render
from backend.apply.domain.shapes import Fact

_MAX_FORM = 2000   # a longer claim can only be a copy of a source text
# Only a summary has more than one sentence. A wrong split makes a new fact, so a short word and an
# abbreviation do not end a sentence: "Assistant of the stellv. Leiter IT".
_ABBREVIATIONS = frozenset(
    "approx incl inkl excl exkl evtl prof corp asst assoc dept dir engl entspr ehem gepr "
    "insb jun kaufm kfm komm exec assist tech dipl deput mind misc sen staatl stellv techn univ verantw vorauss wiss zert".split())
_SENTENCE_END = re.compile(
    r"(?<![^\W\d_])(?P<word>[^\W\d_]{2,})[.!?]\s+(?=(?P<next>[^\W\d_a-z]\w*))")
_SUBJECT = re.compile(r"^(?:i have|habe ich|ich habe|i|ich) (?=.)")
_RESPONSIBLE = re.compile(
    r"^(?P<subject>i am|i was|ich bin|ich war) (?=(?:responsible|verantwortlich) )")
_PLACE_FIRST = re.compile(r"^(?:at|bei|bei der|bei dem) @(?:org|short) (?=.)")
_PLACE_LAST = re.compile(r"(?<=.) (?:at|bei|bei der|bei dem) @(?:org|short)$")
_TEXT_SECTIONS = frozenset(
    "experience education languages certifications projects publications awards".split())
_ITEM_SECTIONS = frozenset({"languages", "certifications"})


@dataclass(frozen=True)
class _Sentence:
    place: str
    text: str               # as `fact_tokens.render` gives it
    takes_subject: bool = False   # "Built X" is the same fact as "I built X"
    is_own: bool = False          # "Responsible for X" is the same fact as "I was responsible"
    is_now: bool = False          # ... and as "I am responsible"


# ── Sentences ────────────────────────────────────────────────────────────────

def _ends_sentence(word: str, next_word: str) -> bool:
    if ROLE.fullmatch(fold(next_word)):
        return False   # "Assistant to the exec. Director"
    if word.isupper():
        return True   # "in IT. Based in ..."
    return (len(word) > 3 and word.lower() not in _ABBREVIATIONS
            and re.search("[aeiouyäöü]", word[-3:].lower()) is not None)


def _sentences(text: str) -> list:
    """The text and each of its sentences. A line break does not end a sentence."""
    line, parts, start = " ".join(text.split()), [], 0
    for end in _SENTENCE_END.finditer(line):
        if _ends_sentence(end["word"], end["next"]):
            parts.append(line[start:end.end()].strip())
            start = end.end()
    return list(dict.fromkeys([line, *parts, line[start:]]))


def _takes_subject(sentence: str) -> bool:
    """True if the sentence starts with a verb, or ends with a German participle."""
    words = re.findall(r"\w+", sentence)
    if not words:
        return False
    is_name = words[0].isupper() and len(words[0]) > 1   # "LED development for BMW"
    folded = [fold(word) for word in words]
    # "Used by 5 customers", "Managed services for ...", "Von 20 Kunden genutzt"
    is_passive = folded[1:2] in (["by"], ["services"]) or bool({"von", "durch"} & set(folded))
    return not is_passive and (
        (not is_name and folded[0] in PAST_VERBS) or folded[-1] in PARTICIPLES)


def _is_same(claim: str, sentence: _Sentence) -> bool:
    """True if the claim has all the words of the sentence and no other fact."""
    for text in (claim, _PLACE_FIRST.sub("", claim), _PLACE_LAST.sub("", claim)):
        if text == sentence.text:
            return True
        if sentence.takes_subject and _SUBJECT.sub("", text) == sentence.text:
            return True
        duty = _RESPONSIBLE.match(text)
        if sentence.is_own and duty and text[duty.end():] == sentence.text:
            return sentence.is_now or duty["subject"] in ("i was", "ich war")
    return False


def _place_of_sentence(claim: str, texts: list) -> str | None:
    return next((s.place for s in texts if s.text and _is_same(claim, s)), None)


# ── Sources ──────────────────────────────────────────────────────────────────

def _strings(value) -> list:
    values = value if isinstance(value, list) else [value]
    return [v for v in values if isinstance(v, str) and v.strip()]


def _own(place: str, sentence: str, names: tuple = (), is_now: bool = True) -> _Sentence:
    """A sentence about the work of the Job Seeker."""
    return _Sentence(place, render(sentence, names), _takes_subject(sentence), True, is_now)


def _entry_texts(place: str, item: dict, entry: forms.Entry) -> list:
    """Only bullets and the description. A list such as `suggested_bullets` is no source."""
    bullets = item.get("bullets") if isinstance(item.get("bullets"), list) else []
    texts = [_own(f"{place}.bullets[{i}]", bullet, entry.names, entry.is_open)
             for i, bullet in enumerate(bullets) if isinstance(bullet, str)]
    # A description can be about the company
    return texts + [_Sentence(place, render(text, entry.names))
                    for text in _strings(item.get("description"))]


def _section_sources(key: str, value, today: date) -> list:
    sources = []
    for i, item in enumerate(value if isinstance(value, list) else [value]):
        place = f"{key}[{i}]"
        if isinstance(item, dict):
            entry = forms.Entry.of(key, item, today)
            sources.append((entry.names, _entry_texts(place, item, entry),
                            [(place, entry.supports)]))
        elif isinstance(item, str):
            items = forms.Items.of([item] if isinstance(value, list) else item, skills=False)
            sources.append(((), [_Sentence(place, render(item))],
                            [(place, items.supports)] if key in _ITEM_SECTIONS else []))
    return sources


def _cv_sources(master_cv: dict, today: date) -> list:
    """(names, sentences, forms) of each part of the CV. A form is `claim -> place or None`.

    A section with an unknown name can be a goal or a job text, so it is no source.
    """
    sources = [source for key, value in master_cv.items() if key in _TEXT_SECTIONS
               for source in _section_sources(key, value, today)]
    for text in _strings(master_cv.get("summary")):
        sentences = _sentences(text)
        years = [forms.years_in_text(sentence, with_role=True) for sentence in sentences]
        sources.append(((), [_own("summary", sentence) for sentence in sentences],
                        [("summary", found.supports) for found in years if found.facts]))
    skills = forms.Items.of(master_cv.get("skills"))
    sources.append(((), [_Sentence("skills", item) for item in skills.texts],
                    [("skills", skills.supports)]))
    return sources


def _answer_sources(verified_answers: list) -> list:
    return [((), [_own(str(a.id), a.value)], [(str(a.id), forms.years_in_text(a.value).supports)])
            for a in verified_answers if a.kind == "fact" and a.value]


def _find_place(text, sources: list) -> str | None:
    if not isinstance(text, str) or hides_text(text):
        return None
    rendered = {}
    for names, texts, checks in sources:
        if names not in rendered:
            rendered[names] = render(text, names)
        claim = rendered[names]
        if not claim:
            return None
        place = _place_of_sentence(claim, texts)
        if place:
            return place
        if len(text) > _MAX_FORM:
            continue
        for place, supports in checks:
            if supports(claim, text):
                return place
    return None


def check_facts(claims: list, master_cv: dict | None, verified_answers: list, *,
                today: date | None = None) -> list[Fact]:
    """One Fact for each claim {"text", "document", "source_ref"}, in the same order.

    `master_cv` is `Resume.json_data` of the confirmed Master CV. Of the Verified Answers, only
    the confirmed facts (kind "fact") are sources. A bullet without its company has a source in
    each entry, so the caller must keep a bullet in its entry.
    """
    from_cv = _cv_sources(master_cv if isinstance(master_cv, dict) else {}, today or date.today())
    from_answers = _answer_sources(verified_answers)
    facts = []
    for index, claim in enumerate(claims):
        source, place = "master_cv", _find_place(claim["text"], from_cv)
        if place is None:
            source, place = "verified_answer", _find_place(claim["text"], from_answers)
        key = f"{index}\n{claim['document']}\n{claim['text']}".encode("utf-8", "replace")
        facts.append(Fact(
            fact_id=hashlib.sha256(key).hexdigest()[:16], text=claim["text"],
            document=claim["document"], source=source if place else None, source_ref=place))
    return facts
