"""Where a fact stands in the documents of a draft, and the facts of the changed documents.

A fact has no place in its stored value. `check_facts` gives the facts in the order of the text,
so the same order gives the place of each fact. The functions change no stored object.
Do not log document text here.
"""
import re
from dataclasses import dataclass

from backend.apply import documents, sources
from backend.apply.domain.fact_forms import _split_line

DRAFTED = ("model_draft", "job_seeker")   # the answers whose text is free


@dataclass(frozen=True)
class Slot:
    """One text of a document. A skill or a label of a skill row is changed as a whole."""
    document: str
    path: tuple
    text: str
    is_whole: bool = False


# ── Places ───────────────────────────────────────────────────────────────────

def _cv_slots(data: dict, master: dict) -> list:
    slots = []
    if isinstance(data.get("summary"), str):
        slots.append(Slot("cv", ("summary",), data["summary"]))
    for i, entry in enumerate(data.get("experience") or []):
        bullets = entry.get("bullets") if isinstance(entry, dict) else None
        slots += [Slot("cv", ("bullet", i, j), bullet)
                  for j, bullet in enumerate(bullets if isinstance(bullets, list) else [])
                  if isinstance(bullet, str)]
    known_labels = documents._rows(master.get("skills"))
    for label, value in documents._rows(data.get("skills") or {}).items():
        if label and label not in known_labels:
            slots.append(Slot("cv", ("label", label), label, is_whole=True))
        slots += [Slot("cv", ("skill", label, k), item, is_whole=True)
                  for k, item in enumerate(documents._items(value))]
    return slots


def slots_of(cv: dict | None, letter: dict | None, answers: list, master: dict) -> list:
    """All texts that can have facts, in the order of the facts."""
    paragraphs = (letter or {}).get("body_paragraphs") or []
    return [
        *_cv_slots(cv or {}, master),
        *(Slot("cover_letter", ("paragraph", i), text)
          for i, text in enumerate(paragraphs) if isinstance(text, str)),
        *(Slot("answer", ("answer", a["question_id"]), a["value"])
          for a in answers if a["source"] in DRAFTED and a["value"])]


def _find(slot: Slot, text: str, start: int) -> tuple | None:
    if slot.is_whole:
        return (0, len(text)) if slot.text == text and not start else None
    words = r"\s+".join(re.escape(word) for word in text.split())   # a fact is one line
    match = re.compile(rf"(?<!\S){words}(?!\S)").search(slot.text, start)
    return match.span() if match else None


def _slot_numbers(facts: list, slots: list, long_sources: frozenset) -> list | None:
    """The slot of each fact, if the texts still give these facts. A sentence can be repeated."""
    parts = [(i, part) for i, slot in enumerate(slots) for part in (
        [slot.text] if slot.is_whole else documents._parts(slot.text, long_sources))]
    if [part for _, part in parts] != [fact["text"] for fact in facts]:
        return None
    return [i for i, _ in parts]


def find_places(facts: list, slots: list, long_sources: frozenset) -> dict:
    """{fact_id: (slot, start, end)}. A fact whose text is gone has no place."""
    places = {}
    for document in {fact["document"] for fact in facts}:
        own = [slot for slot in slots if slot.document == document]
        of_document = [fact for fact in facts if fact["document"] == document]
        numbers = _slot_numbers(of_document, own, long_sources)
        index, start = 0, 0
        for n, fact in enumerate(of_document):
            if numbers and numbers[n] != index:
                index, start = numbers[n], 0
            for i in range(index, len(own)):
                span = _find(own[i], fact["text"], start if i == index else 0)
                if span:
                    places[fact["fact_id"]] = (own[i], *span)
                    index, start = i, span[1]
                    break
    return places


def new_texts(changes: list) -> dict:
    """{(document, path): text} after all `changes`: ((slot, start, end), new text or "")."""
    by_slot = {}
    for (slot, start, end), new in changes:
        by_slot.setdefault(slot, []).append((start, end, new))
    texts = {}
    for slot, edits in by_slot.items():
        text = slot.text
        for start, end, new in sorted(edits, reverse=True):   # the last first: places stay true
            rest = text[end:] if new else text[end:].lstrip(" ")
            if new and rest.strip() and new[-1] not in ".!?":
                new += "."   # else it becomes one sentence with the next one
            text = text[:start] + new + rest
        texts[slot.document, slot.path] = text.strip()
    return texts


# ── The changed documents ────────────────────────────────────────────────────

def _changed_list(values: list, texts: dict, *path) -> list:
    """A text that becomes empty leaves the list."""
    changed = [texts.get((*path, i), value) for i, value in enumerate(values)]
    return [new for i, new in enumerate(changed) if new or (*path, i) not in texts]


def _changed_skills(skills, texts: dict):
    rows = {}
    for label, value in documents._rows(skills).items():
        items = documents._items(value)
        if any(("skill", label, k) in texts for k in range(len(items))):
            items = [item for k, old in enumerate(items) for item in (
                _split_line(texts["skill", label, k]) if ("skill", label, k) in texts else [old])]
            if not items:
                continue
            value = items if isinstance(value, list) else ", ".join(items)
        label = texts.get(("label", label), label)
        if label in rows:
            value = documents._items(rows[label]) + documents._items(value)
        rows[label] = value
    return rows if isinstance(skills, dict) else rows.get("", "")


def changed_cv(data: dict, new: dict) -> dict:
    """The CV with the texts of `new_texts`."""
    texts = {path: text for (document, path), text in new.items() if document == "cv"}
    if not texts:
        return data
    changed = dict(data)
    if ("summary",) in texts:
        changed["summary"] = texts["summary",]
    if isinstance(data.get("experience"), list):
        changed["experience"] = [
            {**entry, "bullets": _changed_list(entry["bullets"], texts, "bullet", i)}
            if isinstance(entry, dict) and isinstance(entry.get("bullets"), list) else entry
            for i, entry in enumerate(data["experience"])]
    if "skills" in data:
        changed["skills"] = _changed_skills(data["skills"], texts)
    return changed


def changed_letter(data: dict, new: dict) -> dict:
    texts = {path: text for (document, path), text in new.items() if document == "cover_letter"}
    if not texts:
        return data
    return {**data, "body_paragraphs": _changed_list(data["body_paragraphs"], texts, "paragraph")}


# ── The facts of the documents ───────────────────────────────────────────────

def _identity(entry) -> tuple:
    keys = ("company", "title", "date", "dates", "years", "year")
    item = entry if isinstance(entry, dict) else {}
    return tuple(str(item.get(key) or "").strip().casefold() for key in keys)


def _master_entries(entries: list, experience: list) -> list:
    """For each CV entry, the index of the same work in the Master CV, or -1.

    A new Master CV can have a new order. Of equal entries, each one takes the next one.
    """
    masters = [_identity(item) for item in experience]
    found, used = [], set()
    for own in map(_identity, entries):
        same = [i for i, master in enumerate(masters) if own[0] and master[0] == own[0]]
        exact = [i for i, master in enumerate(masters) if any(own) and master == own]
        free = [i for i in exact if i not in used]
        index = -1
        if exact:
            index = free[0] if free else -1
        elif len(same) == 1:
            index = same[0]
        used.add(index)
        found.append(index)
    return found


def current_master(db) -> dict:
    row = sources.master_cv(db)
    data = row.json_data if row else {}
    experience = data.get("experience")
    return {**data, "experience": experience if isinstance(experience, list) else []}


def _is_stated(text: str, stated: set) -> bool:
    """True if the claim has a stated text, or is a part of it. The last period can be new."""
    claim = text.rstrip(".!?")
    return any(known in claim or claim in known for known in (s.rstrip(".!?") for s in stated))


def facts_of(cv: dict | None, letter: dict | None, answers: list, master: dict,
             confirmed: list, stated: dict) -> list:
    """All facts of the full texts, with the sources of this moment (ADR-0008).

    `stated`: {question_id: texts that are claims}. The other text of an answer that the Job
    Seeker typed is the answer itself.
    """
    long_sources = documents._long_sources(master, confirmed)
    claims = []
    if cv is not None:
        entries = _master_entries(cv.get("experience") or [], master["experience"])
        claims += [claim if claim["entry"] is None else {**claim, "entry": entries[claim["entry"]]}
                   for claim in documents._cv_claims(cv, master, long_sources)]
    for paragraph in (letter or {}).get("body_paragraphs") or []:
        claims += documents._claims("cover_letter", paragraph, long_sources)
    for answer in answers:
        if answer["source"] in DRAFTED:
            claims += [claim for claim in documents._claims("answer", answer["value"], long_sources)
                       if answer["source"] == "model_draft"
                       or _is_stated(claim["text"], stated.get(answer["question_id"], ()))]
    return documents._facts(claims, master, confirmed)
