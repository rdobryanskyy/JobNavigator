"""Where a fact stands in the documents of a draft, and the facts of the changed documents.

A fact has no place in its stored value. `check_facts` gives the facts in the order of the text,
so the same order gives the place of each fact. The functions change no stored object.
Do not log document text here.
"""
import re
from dataclasses import dataclass

from backend.apply import documents, repo_settings, sources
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
        slots.append(Slot("cv", ("summary",), documents._one_line(data["summary"])))
    for i, entry in enumerate(data.get("experience") or []):
        bullets = entry.get("bullets") if isinstance(entry, dict) else None
        slots += [Slot("cv", ("bullet", i, j), documents._one_line(bullet))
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
        *(Slot("cover_letter", ("paragraph", i), documents._one_line(text))
          for i, text in enumerate(paragraphs) if isinstance(text, str)),
        *(Slot("answer", ("answer", a["question_id"]), documents._one_line(a["value"]))
          for a in answers if a["source"] in DRAFTED and a["value"])]


def _find(slot: Slot, text: str, start: int) -> tuple | None:
    if slot.is_whole:
        return (0, len(text)) if slot.text == text and not start else None
    match = re.compile(rf"(?:^|(?<= )){re.escape(text)}(?= |$)").search(slot.text, start)
    return match.span() if match else None


def find_places(facts: list, slots: list) -> dict:
    """{fact_id: (slot, start, end)}. A fact whose text is gone has no place."""
    places = {}
    for document in {fact["document"] for fact in facts}:
        own = [slot for slot in slots if slot.document == document]
        index, start = 0, 0
        for fact in facts:
            if fact["document"] != document:
                continue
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
            rest = text[end:]
            if new and rest.strip() and new[-1] not in ".!?":
                new += "."   # else it becomes one sentence with the next one
            text = text[:start] + new + rest
        texts[slot.document, slot.path] = documents._one_line(text)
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

def _master_entry(entry, experience: list) -> int:
    """The index of the same work in the Master CV, or -1. A new Master CV can have a new order."""
    def words(item, *keys):
        return [str(item.get(key) or "").strip().casefold() for key in keys]

    if not isinstance(entry, dict):
        return -1
    same = [i for i, item in enumerate(experience) if isinstance(item, dict)
            and words(item, "company") == words(entry, "company")]
    exact = [i for i in same if words(experience[i], "title", "date") == words(
        entry, "title", "date")]
    if exact:
        return exact[0]
    return same[0] if len(same) == 1 else -1


def current_master(db) -> dict:
    row = sources.master_cv(db)
    data = row.json_data if row else {}
    experience = data.get("experience")
    return {**data, "experience": experience if isinstance(experience, list) else []}


def facts_of(db, cv: dict | None, letter: dict | None, answers: list, master: dict,
             stated: set) -> list:
    """All facts of the full texts, with the sources of this moment (ADR-0008).

    `stated`: the texts in the answers that are claims. The other text of an answer that the
    Job Seeker typed is the answer itself.
    """
    confirmed = repo_settings.list_answers(db, kind="fact")
    long_sources = documents._long_sources(master, confirmed)
    claims = []
    if cv is not None:
        entries = [_master_entry(entry, master["experience"])
                   for entry in cv.get("experience") or []]
        claims += [claim if claim["entry"] is None else {**claim, "entry": entries[claim["entry"]]}
                   for claim in documents._cv_claims(cv, master, long_sources)]
    for paragraph in (letter or {}).get("body_paragraphs") or []:
        claims += documents._claims("cover_letter", paragraph, long_sources)
    for answer in answers:
        if answer["source"] in DRAFTED:
            claims += [claim for claim in documents._claims("answer", answer["value"], long_sources)
                       if answer["source"] == "model_draft"
                       or any(text in claim["text"] or claim["text"] in text for text in stated)]
    return documents._facts(claims, master, confirmed)
