"""Greenhouse adapter. It reads a form from the public Job Board API, without a browser.

All text of the answer is untrusted data. It goes into the form structure and controls nothing
(AC-28). An unknown structure stops the read; the adapter does not guess (ADR-0005).
"""
import json
import re
from urllib.parse import parse_qs, urlparse

import httpx

from backend.apply.adapters.base import Adapter, AdapterError
from backend.apply.domain.shapes import FormConsent, FormQuestion, FormStructure
from backend.scraper._shared.bot_wall import is_bot_wall

_API_HOSTS = {  # host of the form -> host of the API, as in scraper/_shared/still_open.py
    "boards.greenhouse.io": "boards-api.greenhouse.io",
    "job-boards.greenhouse.io": "boards-api.greenhouse.io",
    "boards.eu.greenhouse.io": "boards-api.eu.greenhouse.io",
    "job-boards.eu.greenhouse.io": "boards-api.eu.greenhouse.io",
}
_FORM_PATH_RE = re.compile(r"/([A-Za-z0-9][A-Za-z0-9_-]*)/jobs/([0-9]+)/?")
_EMBED_PATH = "/embed/job_app"  # ?for=<board>&token=<job>
_API_URL = "https://{host}/v1/boards/{board}/jobs/{job}?questions=true"
_TIMEOUT_SECONDS = 20
_MAX_BYTES = 2 * 1024 * 1024

_CAPTCHA_RE = re.compile(r"g-recaptcha|h-captcha|cf-turnstile", re.IGNORECASE)
_PASSWORD_RE = re.compile(r"""type=["']?password""", re.IGNORECASE)
_LOGIN_PATH_RE = re.compile(r"\b(?:sign|log)[-_]?in\b", re.IGNORECASE)

_SELECT_TYPES = ("multi_value_single_select", "multi_value_multi_select")
_FIELD_TYPES = ("input_text", "input_file", "textarea", "input_hidden", *_SELECT_TYPES)

# The API gives flags only: not the text of a consent, and not whether it is mandatory. So
# `required` is always None, and Unattended Mode cannot accept a text that no person saw (AC-13).
_NO_TEXT = "Greenhouse does not give the text of the employer. Read it on the application page."
_GENERAL_CONSENT = ("gdpr_consent_given",
                    "Consent to collect, store and process your personal data.")
_DETAIL_CONSENTS = {  # flag -> consent id, text
    "requires_processing_consent": (
        "gdpr_processing_consent_given", "Consent to process your personal data for this application."),
    "requires_retention_consent": (
        "gdpr_retention_consent_given", "Consent to keep your personal data after this application."),
}
_DEMOGRAPHIC_CONSENTS = {
    "demographic_data_consent_applies": (
        "gdpr_demographic_data_consent_given", "Consent to process your answers to the demographic questions."),
}
_CONSENT_FLAGS = {"requires_consent", *_DETAIL_CONSENTS, *_DEMOGRAPHIC_CONSENTS}


class GreenhouseAdapter(Adapter):
    system = "greenhouse"

    async def _read_form(self, url: str) -> FormStructure:
        response, body = await self._get(_api_url(url))
        return _form_structure(_job(response, body))

    async def _get(self, url: str) -> tuple[httpx.Response, bytes]:
        """One GET without redirects. The body has a size limit."""
        body = bytearray()
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=_TIMEOUT_SECONDS,
                                         follow_redirects=False) as client:
                async with client.stream("GET", url,
                                         headers={"Accept-Encoding": "identity"}) as response:
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > _MAX_BYTES:
                            raise AdapterError("form_unreadable", "the answer is too large")
        except httpx.HTTPError as error:
            raise AdapterError("technical_failure", type(error).__name__) from error
        return response, bytes(body)


def _api_url(url: str) -> str:
    """The API address of the job of a form URL. Only https and the known hosts."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname
    except ValueError:
        raise AdapterError("channel_unsupported", "the URL is not valid") from None
    if parsed.scheme != "https" or host not in _API_HOSTS:
        raise AdapterError("channel_unsupported", "not a Greenhouse form URL")
    match = _FORM_PATH_RE.fullmatch(_job_path(parsed))
    if not match:
        raise AdapterError("form_unreadable", "the URL does not name a job")
    return _API_URL.format(host=_API_HOSTS[host], board=match[1], job=match[2])


def _job_path(parsed) -> str:
    """The path of the job. An embed link has the board and the job in its query."""
    if parsed.path.rstrip("/") != _EMBED_PATH:
        return parsed.path
    query = parse_qs(parsed.query)
    boards, jobs = query.get("for", []), query.get("token", [])
    return f"/{boards[0]}/jobs/{jobs[0]}" if len(boards) == len(jobs) == 1 else ""


def _asks_for_login(response: httpx.Response) -> bool:
    """A redirect to a login page. Only the path counts, not the host or the query."""
    if not response.is_redirect:
        return False
    try:
        path = urlparse(response.headers.get("location", "")).path
    except ValueError:
        return False
    return bool(_LOGIN_PATH_RE.search(path))


def _job(response: httpx.Response, body: bytes) -> dict:
    """The job object of the answer, or the reason why there is none (AC-10)."""
    status = response.status_code
    try:
        job = json.loads(body)
    except (ValueError, RecursionError):
        job = None
    if status == 200 and isinstance(job, dict):
        return job

    page = body.decode("utf-8", errors="replace") if job is None else ""
    if is_bot_wall(page) or _CAPTCHA_RE.search(page):
        raise AdapterError("captcha_required")
    if status == 401 or _PASSWORD_RE.search(page) or _asks_for_login(response):
        raise AdapterError("login_required")
    if status == 429 or status >= 500:
        raise AdapterError("technical_failure", f"HTTP {status}")
    if status != 200 or not body.strip():
        raise AdapterError("form_unreadable", f"HTTP {status}")
    raise _unknown("the answer is not a job object")


def _unknown(detail: str) -> AdapterError:
    return AdapterError("form_structure_unknown", detail)


def _objects(value) -> list[dict]:
    """A list of objects. An absent list is empty."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise _unknown("a list of objects is necessary")
    return value


def _text(value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _unknown("a text is absent")
    return value


def _options(values) -> list[str]:
    options = [_text(value.get("label")) for value in _objects(values)]
    if not options:
        raise _unknown("a selection has no options")
    return options


def _question(question_id: str, raw: dict, options: list[str]) -> FormQuestion:
    if not isinstance(raw.get("required"), bool):
        raise _unknown("the mandatory state of a question is not clear")
    return {"question_id": question_id, "text": _text(raw.get("label")),
            "required": raw["required"], "options": options}


def _field_question(raw: dict) -> FormQuestion | None:
    """One question of its fields. None: all fields are hidden."""
    fields = _objects(raw.get("fields"))
    if not fields or any(field.get("type") not in _FIELD_TYPES for field in fields):
        raise _unknown("the fields of a question are not known")
    visible = [field for field in fields if field["type"] != "input_hidden"]
    if not visible:
        return None
    first = visible[0]
    options = _options(first.get("values")) if first["type"] in _SELECT_TYPES else []
    return _question(_text(first.get("name")), raw, options)


def _demographic_question(raw: dict) -> FormQuestion:
    if raw.get("type") not in _SELECT_TYPES or not isinstance(raw.get("id"), int):
        raise _unknown("a demographic question is not known")
    return _question(f"demographic_{raw['id']}", raw, _options(raw.get("answer_options")))


def _questions(job: dict) -> list[FormQuestion]:
    main = _objects(job.get("questions"))
    if not main:
        raise AdapterError("form_unreadable", "the form has no questions")
    compliance = [question for block in _objects(job.get("compliance"))
                  for question in _objects(block.get("questions"))]
    demographic = job.get("demographic_questions")
    if demographic is not None and not isinstance(demographic, dict):
        raise _unknown("the demographic block is not an object")

    with_fields = [*main, *_objects(job.get("location_questions")), *compliance]
    questions = [question for question in map(_field_question, with_fields) if question]
    questions += map(_demographic_question, _objects((demographic or {}).get("questions")))
    if len({question["question_id"] for question in questions}) != len(questions):
        raise _unknown("two questions have the same id")
    return questions


def _asked(rule: dict, consents: dict) -> list[tuple[str, str]]:
    """The consents whose flag is present and not false. An unclear flag also counts."""
    return [consent for flag, consent in consents.items() if rule.get(flag, False) is not False]


def _rule_consents(rule: dict) -> list[FormConsent]:
    """The consents of one GDPR rule. An unknown consent flag stops the read."""
    if rule.get("type") != "gdpr":
        raise _unknown("a data rule is not known")
    if any(value is not False and flag not in _CONSENT_FLAGS
           and ("consent" in flag or flag.startswith("requires_")) for flag, value in rule.items()):
        raise _unknown("a consent of a data rule is not known")
    asked = _asked(rule, _DETAIL_CONSENTS)
    if not asked and rule.get("requires_consent") is not False:
        asked = [_GENERAL_CONSENT]  # one checkbox for all purposes
    return [{"consent_id": consent_id, "text": f"{text} {_NO_TEXT}", "required": None}
            for consent_id, text in (*asked, *_asked(rule, _DEMOGRAPHIC_CONSENTS))]


def _form_structure(job: dict) -> FormStructure:
    consents = [consent for rule in _objects(job.get("data_compliance"))
                for consent in _rule_consents(rule)]
    if len({consent["consent_id"] for consent in consents}) != len(consents):
        raise _unknown("two data rules give the same consent")
    return {"questions": _questions(job), "consents": consents}
