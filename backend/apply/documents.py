"""Tailored CV, Cover Letter and Open Answer drafts of an Application (AC-01, AC-08, AC-27).

Each model call is local-only (ADR-0007). The text of the vacancy and of the form goes into a
prompt fence, and the reply gives text only (AC-28). `facts.check_facts` finds the source of
each sentence (ADR-0008). Do not log document text, companies or titles here.
"""
import copy
import json
import re
from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace
from uuid import UUID

from backend.accounts.settings import get_setting
from backend.analyzer import llm_client
from backend.analyzer.cover_letter_generator import (
    build_cover_letter_prompt, resolve_voice_instruction,
)
from backend.analyzer.cv_scorer import _flatten_resume
from backend.analyzer.grounding_rules import APPLICATION_GROUNDING
from backend.analyzer.llm_logger import track_llm_call
from backend.analyzer.model_json import UNPARSEABLE_MESSAGE, ModelReplyError, require_model_json
from backend.analyzer.prompt_fence import fence
from backend.apply import repo_settings, sources
from backend.apply.domain.fact_forms import _split_items, _split_line
from backend.apply.domain.questions import match_option, question_country, question_kind
from backend.apply.domain.shapes import Fact, FormQuestion, Question
from backend.apply.facts import _sentences, check_facts
from backend.models.db import CoverLetter, Job, Resume

_LENGTH = "standard"
# No word that the two languages have ("an", "in", "team")
_WORDS = {
    "German": frozenset(
        "und oder der die das den dem des ein eine einen einem einer mit für wir du sie ist sind "
        "bei beim dein deine ihr ihre ihren zu zur zum im auf von vom nach unser unsere unseres "
        "werden als sowie nicht aufgaben profil kenntnisse erfahrung".split()),
    "English": frozenset("and or the with for we you your our is are of to on be will".split()),
}
_GERMAN_LETTER = re.compile("[äöüß]")
# Fixed lines, so that the header lines of the letter have no text of the model
_LETTER_LINES = {   # greeting, closing, date
    "German": ("Sehr geehrte Damen und Herren,", "Mit freundlichen Grüßen", "%d.%m.%Y"),
    "English": ("Dear Hiring Team,", "Sincerely,", "%B %d, %Y"),
}
_LOG_PURPOSES = {"cv_tailor": "tailor"}   # settings name -> `llm_call_log.purpose`, if different
_DRAFT_FORMAT = (
    'Return ONLY this JSON: {"answers": [{"question_id": "...", "answer": "...", '
    '"source_ref": "place of the source in the Master CV"}]}')


class NoMasterCV(Exception):
    """The account has no confirmed Master CV."""


@dataclass(frozen=True)
class Documents:
    resume_id: UUID
    cover_letter_id: UUID
    answers: list[Question]
    facts: list[Fact]


@dataclass(frozen=True)
class _Request:
    """What the model calls need. It has no row, so no transaction stays open during a call."""
    job_id: UUID
    language: str
    posting: str
    master: dict


def _language(text: str) -> str:
    words = re.findall(r"\w+", text.lower())
    hits = {name: sum(word in known for word in words) for name, known in _WORDS.items()}
    german = hits["German"] + sum(bool(_GERMAN_LETTER.search(word)) for word in words)
    return "German" if german > hits["English"] else "English"


def _short_posting(request: _Request) -> str:
    """A long page must not push the Master CV out of the context of a local model."""
    from backend.api.routes_resumes import TAILOR_JD_MAX

    return request.posting[:TAILOR_JD_MAX]


def _system(role: str, language: str) -> str:
    return (f"{role} Output only the requested JSON. Write the text in {language}.\n\n"
            f"{APPLICATION_GROUNDING}")


async def _ask(purpose: str, call, request: _Request, prompt: str, system: str, **options) -> dict:
    """One model call with its llm_call_log row. The reply as a JSON object."""
    config = llm_client.resolve_llm_config(purpose)
    async with track_llm_call(_LOG_PURPOSES.get(purpose, purpose), config["provider"],
                              config["model"], job_id=request.job_id) as tracker:
        reply = tracker.record(await call(prompt, system, **options))
    result = require_model_json(reply["text"])
    if not isinstance(result, dict):
        raise ModelReplyError(UNPARSEABLE_MESSAGE)
    return result


# ── Tailored CV ──────────────────────────────────────────────────────────────

def _strings(value) -> list:
    return [v for v in value if isinstance(v, str) and v.strip()] if isinstance(value, list) else []


def _entry(base, reply) -> dict:
    """The master entry with the bullets of the reply."""
    if not isinstance(base, dict):
        return base
    kept = {key: value for key, value in base.items() if key != "suggested_bullets"}
    bullets = _strings(reply.get("bullets")) if isinstance(reply, dict) else []
    return {**kept, "bullets": bullets} if bullets else kept


def _tailored_data(master: dict, reply: dict) -> dict:
    """A new CV. The model changes only the summary, the bullets and the skills."""
    data = {key: copy.deepcopy(value) for key, value in master.items() if not key.startswith("_")}
    if isinstance(reply.get("summary"), str):
        data["summary"] = reply["summary"]
    if isinstance(reply.get("skills"), dict):
        data["skills"] = reply["skills"]
    if isinstance(data.get("experience"), list):
        new = reply.get("experience") if isinstance(reply.get("experience"), list) else []
        data["experience"] = [_entry(base, new[i] if i < len(new) else None)
                              for i, base in enumerate(data["experience"])]
    return data


async def _tailor(template: str, request: _Request) -> dict:
    sections = {key: request.master.get(key) for key in ("summary", "experience", "skills")}
    prompt = (template
              .replace("{resume_json}", json.dumps(sections, indent=2, ensure_ascii=False))
              .replace("{job_description}", fence(_short_posting(request))))
    reply = await _ask("cv_tailor", llm_client.call_cv_tailor_llm, request, prompt,
                       _system("You are an expert resume tailor.", request.language),
                       max_tokens=3000)
    return _tailored_data(request.master, reply)


# ── Cover Letter and drafts ──────────────────────────────────────────────────

async def _write_letter(voice: str, template: str, request: _Request) -> list:
    """The body paragraphs of the letter."""
    prefix, prompt = build_cover_letter_prompt(
        request.master, {}, request.posting, voice, _LENGTH, template)
    reply = await _ask("cover_letter", llm_client.call_cover_letter_llm, request, prompt,
                       _system("You are an expert cover-letter writer.", request.language),
                       max_tokens=1500, cached_prefix=prefix)
    paragraphs = [p.strip() for p in _strings(reply.get("body_paragraphs"))]
    if not paragraphs:
        raise ModelReplyError(UNPARSEABLE_MESSAGE)
    return paragraphs


async def _draft_answers(request: _Request, questions: list, confirmed: list) -> dict:
    """{question_id: (answer, source_ref)} for the questions that the model answered."""
    if not questions:
        return {}
    asked = [{key: q[key] for key in ("question_id", "text", "options")} for q in questions]
    prompt = "\n\n".join([
        "Draft an answer to each question of the application form.",
        "=== MASTER CV ===\n" + _flatten_resume(request.master),
        "=== CONFIRMED FACTS ===\n" + ("\n".join(a.value for a in confirmed) or "(none)"),
        fence(_short_posting(request)),
        fence(json.dumps(asked, indent=2, ensure_ascii=False), "FORM QUESTIONS"),
        _DRAFT_FORMAT])
    reply = await _ask("autofill", llm_client.call_autofill_llm, request, prompt,
                       _system("You draft answers for a job application form.", request.language),
                       max_tokens=1500)
    found = reply.get("answers") if isinstance(reply.get("answers"), list) else []
    return {str(a.get("question_id")): (a["answer"].strip(), a.get("source_ref"))
            for a in found if isinstance(a, dict) and isinstance(a.get("answer"), str)}


def _answer(question: FormQuestion, drafts: dict) -> Question:
    value = drafts.get(question["question_id"], (None, None))[0] or None
    if value and question["options"]:
        value = match_option(value, question["options"])
    return Question(**copy.deepcopy(question), kind=question_kind(question["text"]),
                    country=question_country(question["text"]), value=value,
                    source="model_draft" if value else None, verified_answer_id=None)


# ── Facts ────────────────────────────────────────────────────────────────────

def _one_line(text) -> str:
    return " ".join(str(text).split())


def _long_sources(master: dict, confirmed: list) -> frozenset:
    """The bullets and confirmed facts. `facts.py` takes each one as one text, not by sentence."""
    entries = [e for e in master.get("experience") or [] if isinstance(e, dict)]
    return frozenset(_one_line(text) for text in (
        *(bullet for entry in entries for bullet in _strings(entry.get("bullets"))),
        *(answer.value for answer in confirmed)))


def _source_at(line: str, long_sources: frozenset) -> tuple | None:
    """(start, end) of the first, longest source text that stands on its own in the line."""
    found = []
    for source in filter(None, long_sources):
        after = "(?=$| )" if source[-1] in ".!?" else "$"   # else more words can change it
        match = re.search(rf"(?:^|(?<=[.!?] )){re.escape(source)}{after}", line)
        if match:
            found.append((match.start(), -match.end()))
    return (min(found)[0], -min(found)[1]) if found else None


def _parts(text: str, long_sources: frozenset) -> list:
    """The sentences of a text. The sentences of one source text stay together."""
    line, parts = _one_line(text), []
    while line:
        place = _source_at(line, long_sources)
        before = line[:place[0]].strip() if place else line
        if before:
            sentences = _sentences(before)   # the full text first, then its sentences
            parts += sentences[1:] or sentences
        if place:
            parts.append(line[place[0]:place[1]])
        line = line[place[1]:].strip() if place else ""
    return parts


def _claim(document: str, text: str, *, source_ref=None, entry=None, copied=False) -> dict:
    """`entry`: the experience entry of a bullet. `copied`: a skill of the same master row."""
    return {"text": text, "document": document, "source_ref": source_ref, "entry": entry,
            "copied": copied}


def _claims(document: str, text, long_sources: frozenset, **place) -> list:
    if not isinstance(text, str) or not text.strip():
        return []
    return [_claim(document, part, **place) for part in _parts(text, long_sources)]


def _rows(skills) -> dict:
    return skills if isinstance(skills, dict) else {"": skills}


def _items(value) -> list:
    """The items of a skill row. An element of a list is one item."""
    items = value if isinstance(value, list) else _split_line(str(value or ""))
    return [_one_line(item) for item in items if str(item).strip()]


def _copied_items(value, master_value) -> set:
    """The items that stay true in a row with the same label.

    "Rust, basics only" is not the skill "Rust": one part of such a line is no copy.
    """
    if value == master_value or isinstance(master_value, list):
        return set(_items(master_value))
    return {_one_line(item) for item in _split_items(master_value)}


def _skill_claims(skills, master_skills) -> list:
    """Each skill, and each label that the Master CV does not have."""
    master, claims = _rows(master_skills), []
    for label, value in _rows(skills).items():
        if label not in master and label:
            claims.append(_claim("cv", label))
        copied = _copied_items(value, master[label]) if label in master else set()
        claims += [_claim("cv", item, copied=item in copied) for item in _items(value)]
    return claims


def _cv_claims(data: dict, master: dict, long_sources: frozenset) -> list:
    claims = _claims("cv", data.get("summary"), long_sources)
    for i, entry in enumerate(data.get("experience") or []):
        for bullet in _strings(entry.get("bullets")) if isinstance(entry, dict) else []:
            claims += _claims("cv", bullet, long_sources, entry=i)
    return claims + _skill_claims(data.get("skills") or {}, master.get("skills"))


def _facts(claims: list, master: dict, confirmed: list) -> list[Fact]:
    """A bullet has a source only in its own entry, also if the claim names no company."""
    facts = check_facts(claims, master, confirmed)
    for index, claim in enumerate(claims):
        entry = claim["entry"]
        if claim["copied"]:
            facts[index] = Fact(**{**facts[index], "source": "master_cv", "source_ref": "skills"})
        if entry is None:
            continue
        own = {"experience": [item if i == entry else {}
                              for i, item in enumerate(master["experience"])]}
        found = check_facts([claim], own, confirmed)[0]
        facts[index] = Fact(**{**facts[index], "source": found["source"],
                               "source_ref": found["source_ref"]})
    return facts


# ── Save ─────────────────────────────────────────────────────────────────────

def _save(db, job, base, data: dict, paragraphs: list, voice_id: str, language: str) -> tuple:
    """The new Tailored CV and Cover Letter rows, in one transaction."""
    from backend.api.routes_cover_letters import _default_template_id

    label = f"{job.company} \u2014 {job.title}" if job.company else (job.title or "Job")
    resume = Resume(name=f"{base.name} \u2192 {label}", is_base=False, parent_id=base.id,
                    job_id=job.id, template=base.template, page_format=base.page_format,
                    json_data=data)
    db.add(resume)
    db.flush()
    header = data.get("header") or {}
    greeting, closing, date_format = _LETTER_LINES[language]
    letter = CoverLetter(
        name=label, job_id=job.id, resume_id=resume.id, voice=voice_id, length=_LENGTH,
        template=_default_template_id(db, base.template),
        page_format=base.page_format or "letter",
        json_data={
            "header": {"name": header.get("name", ""),
                       "contact_items": header.get("contact_items", [])},
            "recipient": {"company": job.company or "", "manager": "", "address": ""},
            "date": date.today().strftime(date_format),
            "greeting": greeting, "body_paragraphs": paragraphs, "closing": closing,
            "signature": header.get("name", "")})
    db.add(letter)
    db.commit()
    return resume.id, letter.id


async def create_documents(db, job_id, questions=(), *, posting: str | None = None) -> Documents:
    """Make the documents and drafts for a vacancy. It commits and saves no ApplicationPackage.

    `questions`: open questions only, without sensitive questions (AC-07).
    `posting`: the text of the vacancy now. Without it, the saved description.
    NoMasterCV, LocalAIUnavailable, NonRetryableLLMError, ModelReplyError: no row is saved.
    """
    base = sources.master_cv(db)
    if base is None:
        raise NoMasterCV("Confirm a Master CV first")
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        raise LookupError("The vacancy does not exist")
    text = posting or job.description or job.cached_page_text or ""
    request = _Request(job.id, _language(text),
                       f"Company: {job.company}\nTitle: {job.title}\n\n{text}",
                       copy.deepcopy(base.json_data))
    confirmed = [SimpleNamespace(id=a.id, kind=a.kind, value=a.value)
                 for a in repo_settings.list_answers(db, kind="fact")]
    cv_prompt = get_setting(db, "cv_tailor_prompt")
    letter_prompt = get_setting(db, "cover_letter_prompt")
    voice_id, voice = resolve_voice_instruction(db, None)
    db.commit()   # no transaction stays open during the model calls

    with llm_client.local_only():
        data = await _tailor(cv_prompt, request)
        paragraphs = await _write_letter(voice, letter_prompt, request)
        drafts = await _draft_answers(request, list(questions), confirmed)

    answers = [_answer(q, drafts) for q in questions]
    long_sources = _long_sources(request.master, confirmed)
    claims = _cv_claims(data, request.master, long_sources)
    claims += [c for p in paragraphs for c in _claims("cover_letter", p, long_sources)]
    for answer in answers:
        _, source_ref = drafts.get(answer["question_id"], (None, None))
        claims += _claims("answer", answer["value"], long_sources, source_ref=source_ref)
    facts = _facts(claims, request.master, confirmed)
    resume_id, letter_id = _save(db, job, base, data, paragraphs, voice_id, request.language)
    return Documents(resume_id, letter_id, answers, facts)
