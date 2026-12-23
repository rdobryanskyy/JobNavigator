"""Greenhouse adapter. It reads a form from the public Job Board API, without a browser. It
fills and sends the form in a browser page of the caller.

All text of the answer and of the page is untrusted data. It controls nothing (AC-28). An
unknown structure stops the action; the adapter does not guess (ADR-0005).
"""
import html
import json
import re
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
from playwright.async_api import Error as PlaywrightError

from backend.apply.adapters.base import Adapter, AdapterError
from backend.apply.domain.questions import match_option
from backend.apply.domain.shapes import FormConsent, FormQuestion, FormStructure
from backend.apply.domain.text import normalize_text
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

# The page markers come from invented pages. Compare them with a real form before a person
# adds "greenhouse" to CONFIRMED_SYSTEMS.
_FORM = "#application_form"
_CONTROLS = f"{_FORM} :is(input, select, textarea), :is(input, select, textarea)[form=application_form]"
_BUTTONS = f"{_FORM} :is(button:not([type]), button[type=submit], input[type=submit])"
_CAPTCHA = '.g-recaptcha, .h-captcha, .cf-turnstile, iframe[src*="captcha"]'
_MARKED = f'{_FORM} [aria-invalid="true"]'
_CONFIRMATION = f"html:not(:has({_FORM})) #application_confirmation"
_RESULT_TIMEOUT_MS = 10_000
_NOT_SENT_TYPES = ("hidden", "submit", "button", "reset", "image")
_TEXT_TYPES = ("text", "email", "tel", "url", "number", "date", "search", "textarea")
_SELECT_CONTROLS = ("select-one", "select-multiple")
_BOX_TYPES = ("checkbox", "radio")
# The label of a field. A group of boxes has it in the legend.
_LABEL_JS = """field => {
    const group = ['checkbox', 'radio'].includes(field.type) && field.closest('fieldset');
    const label = group ? group.querySelector('legend') : field.labels && field.labels[0];
    if (!label) return field.getAttribute('aria-label') || '';
    const copy = label.cloneNode(true);
    copy.querySelectorAll('input, select, textarea').forEach(control => control.remove());
    return copy.textContent;
}"""
_BOX_LABEL_JS = "box => (box.labels[0]?.textContent || '').trim()"
_OPTIONS_JS = "select => Array.from(select.options, option => [option.text.trim(), option.value])"


class GreenhouseAdapter(Adapter):
    system = "greenhouse"

    async def _read_form(self, url: str) -> FormStructure:
        response, body = await self._get(_api_url(url))
        return _form_structure(_job(response, body))

    async def _fill(self, page, content):
        """Fill the form with the approved content. It does not click."""
        try:
            await _keep_data_on_the_form_host(page)
            await _require_no_obstacle(page)
            await _require_form(page)
            await _fill_form(page, content)
        except PlaywrightError as error:
            raise AdapterError("technical_failure", type(error).__name__) from error

    async def _submit(self, page):
        """One click. After the click, only `recognize_confirmation` gives the result."""
        try:
            await _keep_data_on_the_form_host(page)
            await _require_no_obstacle(page)
            button = await _require_form(page)
            if not await page.eval_on_selector(_FORM, "form => form.checkValidity()"):
                raise AdapterError("value_rejected", "the form has a field that is not valid")
            if await page.locator(_MARKED).count():  # after the click, a mark is always new
                raise AdapterError("value_rejected", "the form marks a field")
            await button.click(trial=True)  # a button that cannot be clicked stops here
        except PlaywrightError as error:
            raise AdapterError("technical_failure", type(error).__name__) from error
        try:
            await button.click()
        except PlaywrightError:
            pass  # the click can have an effect: the result is not clear, and no second click

    async def _recognize_confirmation(self, page):
        """The confirmation text, or None if the result is not clear."""
        result = page.locator(_CONFIRMATION).or_(page.locator(_MARKED)).first
        try:
            await result.wait_for(state="attached", timeout=_RESULT_TIMEOUT_MS)
            await page.wait_for_load_state()  # a form page that is not complete has no form yet
            if await page.locator(_MARKED).count():
                raise AdapterError("value_rejected", "the form marks a field")
            confirmation = page.locator(_CONFIRMATION)
            return await confirmation.first.inner_text() if await confirmation.count() else None
        except PlaywrightError:
            return None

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


# ── Browser page ─────────────────────────────────────────────────────────────


def _origin(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    return parsed.scheme, parsed.netloc


async def _keep_data_on_the_form_host(page) -> None:
    """From now on, the browser sends no request to a different origin than that of the form.

    A browser does not give a redirected request to this handler. So the handler follows no
    redirect: it gives a page that starts a new GET, and the handler examines that request.
    """
    origin = _origin(page.url)

    async def _examine(route):
        request = route.request
        if _origin(request.url) != origin:
            return await route.abort()
        try:
            response = await route.fetch(max_redirects=0)
        except PlaywrightError:
            return await route.abort()
        if not 300 <= response.status < 400:
            return await route.fulfill(response=response)
        target = urljoin(request.url, response.headers.get("location", ""))
        # 307 and 308 send the body again, so they never continue
        if (response.status not in (301, 302, 303) or not request.is_navigation_request()
                or _origin(target) != origin):
            return await route.abort()
        await route.fulfill(
            status=200, content_type="text/html",
            body=f'<meta http-equiv="refresh" content="0;url={html.escape(target)}">')

    await page.context.route("**/*", _examine)
    # The handler does not get WebSockets. This rule of the browser stops them.
    await page.evaluate("""() => document.head.append(Object.assign(
        document.createElement('meta'),
        {httpEquiv: 'Content-Security-Policy', content: "connect-src 'self'"}))""")


async def _require_no_obstacle(page) -> None:
    """A CAPTCHA or a login stops the action. The adapter never goes around them."""
    if await page.locator(_CAPTCHA).count() or is_bot_wall(await page.content()):
        raise AdapterError("captcha_required")
    if await page.locator("input[type=password]").count():
        raise AdapterError("login_required")


async def _require_form(page):
    """The one submit button of the application form. The form must send to its own host."""
    buttons = await page.query_selector_all(_BUTTONS)
    if await page.locator(_FORM).count() != 1 or len(buttons) != 1:
        raise _unknown("the page has no application form with one submit button")
    targets = await buttons[0].evaluate("""button => [
        button.form.getAttribute('action'), button.getAttribute('formaction')
    ].filter(Boolean).map(target => new URL(target, document.baseURI).href)""")
    if any(_origin(target) != _origin(page.url) for target in targets):
        raise _unknown("the form sends to a different host")
    return buttons[0]


async def _controls(page) -> dict[str, list]:
    """name -> [(element, type)] of all fields that the form can send."""
    controls: dict[str, list] = {}
    for element in await page.query_selector_all(_CONTROLS):
        name, kind = await element.evaluate("field => [field.getAttribute('name'), field.type]")
        if name and kind not in _NOT_SENT_TYPES:
            controls.setdefault(name, []).append((element, kind))
    return controls


async def _require_same_fields(page, content) -> dict[str, list]:
    """The fields of the page are those of the content. A difference is a changed form."""
    controls = await _controls(page)
    expected = {question["question_id"] for question in content["questions"]}
    expected |= {f"data_compliance[{consent['consent_id']}]" for consent in content["consents"]}
    if set(controls) != expected or not set(content["files"]) <= expected:
        raise _unknown("the fields of the form are not those of the content")
    # The "0" of a hidden field belongs to a checkbox that is not checked
    if await page.eval_on_selector(_FORM, """form => Array.from(form.elements).some(field =>
            field.type === 'hidden' && (field.name || '').startsWith('data_compliance[')
            && !['', '0', 'false'].includes(field.value))"""):
        raise _unknown("the form gives a consent in a hidden field")
    return controls


async def _option_labels(fields: list) -> list[str]:
    """The options of the page. An option with an empty value is not an answer."""
    element, kind = fields[0]
    if kind in _SELECT_CONTROLS:
        return [label for label, sent in await element.evaluate(_OPTIONS_JS) if sent]
    if kind in _BOX_TYPES:
        return [await box.evaluate(_BOX_LABEL_JS) for box, _ in fields]
    return []


async def _require_same_question(fields: list, question: dict) -> None:
    """The same field name can get a new text, and then the approved answer is wrong (AC-03)."""
    element, kind = fields[0]
    label = await element.evaluate(_LABEL_JS)
    if kind != "file" and normalize_text(label) != normalize_text(question["text"]):
        raise _unknown("the text of a question changed")
    shown = sorted(map(normalize_text, await _option_labels(fields)))
    if shown != sorted(map(normalize_text, question["options"])):
        raise _unknown("the options of a question changed")


async def _fill_form(page, content) -> None:
    controls = await _require_same_fields(page, content)
    for question in content["questions"]:
        fields = controls[question["question_id"]]
        file = content["files"].get(question["question_id"])
        if question["required"] and not (question["value"] or file):
            raise AdapterError("value_rejected", "a mandatory question has no answer")
        await _require_same_question(fields, question)
        await _fill_question(fields, question, file)
    for consent in content["consents"]:  # an unchecked consent stays empty (AC-24)
        for element, kind in controls[f"data_compliance[{consent['consent_id']}]"]:
            if kind != "checkbox":
                raise _unknown("a consent is not a checkbox")
            await element.set_checked(consent["accepted"] is True)
    # A script of the page can add a field, or change one that is already complete
    await _require_values(await _require_same_fields(page, content), content)
    if not await page.eval_on_selector(_FORM, "form => form.checkValidity()"):
        raise AdapterError("value_rejected", "the form has a field that is not valid")


async def _require_values(controls: dict, content) -> None:
    """Each field has the approved value at the end."""
    for question in content["questions"]:
        file = content["files"].get(question["question_id"])
        if not await _has_value(controls[question["question_id"]], question, file):
            raise AdapterError("value_rejected", "the page changed an answer")
    for consent in content["consents"]:
        for element, _ in controls[f"data_compliance[{consent['consent_id']}]"]:
            if await element.is_checked() != (consent["accepted"] is True):
                raise AdapterError("value_rejected", "the page changed a consent")


async def _has_value(fields: list, question: dict, file: bytes | None) -> bool:
    element, kind = fields[0]
    value = question["value"]
    if kind == "file":
        files = await element.evaluate("field => Array.from(field.files, f => [f.name, f.size])")
        return files == ([[f"{question['question_id']}.pdf", len(file)]] if file else [])
    if kind in _SELECT_CONTROLS:
        chosen = await element.evaluate(
            "select => Array.from(select.selectedOptions).filter(o => o.value).map(o => o.text.trim())")
    elif kind in _BOX_TYPES:
        chosen = [await box.evaluate(_BOX_LABEL_JS) for box, _ in fields if await box.is_checked()]
    else:
        return await element.input_value() == _field_text(value)
    return len(chosen) == bool(value) and all(match_option(value, [label]) for label in chosen)


async def _fill_question(fields: list, question: dict, file: bytes | None) -> None:
    """Fill or empty the fields of one question, as their type makes necessary."""
    element, kind = fields[0]
    value = question["value"]
    if kind == "file" and len(fields) == 1 and not value:
        if file:
            await element.set_input_files({"name": f"{question['question_id']}.pdf",
                                           "mimeType": "application/pdf", "buffer": file})
    elif file:
        raise _unknown("a file has no file field")
    elif kind in _BOX_TYPES:
        await _fill_boxes(fields, value)
    elif len(fields) != 1:
        raise _unknown("two fields have the same name")
    elif kind in _SELECT_CONTROLS:
        await _fill_select(element, kind, value)
    elif kind in _TEXT_TYPES:
        await _fill_text(element, value)
    else:
        raise _unknown("the type of a field is not known")


def _field_text(value: str | None) -> str:
    return (value or "").replace("\r\n", "\n")


async def _fill_text(element, value: str | None) -> None:
    text = _field_text(value)
    try:
        await element.fill(text)
    except PlaywrightError as error:
        raise AdapterError("value_rejected", type(error).__name__) from error
    if await element.input_value() != text:  # for example, `maxlength` cuts the value
        raise AdapterError("value_rejected", "the field does not keep the value")


def _option_index(value: str, labels: list[str]) -> int:
    option = match_option(value, labels)
    if option is None:
        raise AdapterError("value_rejected", "no option is equal to the answer")
    return labels.index(option)


async def _fill_select(element, kind: str, value: str | None) -> None:
    """Without an answer, only the option with the empty value is correct."""
    options = await element.evaluate(_OPTIONS_JS)
    if not value and kind == "select-multiple":
        await element.evaluate("""select => {
            Array.from(select.options).forEach(option => { option.selected = false; });
            select.dispatchEvent(new Event('change', {bubbles: true}));
        }""")
        return
    if value:
        real = [(index, label) for index, (label, sent) in enumerate(options) if sent]
        index = real[_option_index(value, [label for _, label in real])][0]
    else:
        index = next((i for i, (_, sent) in enumerate(options) if not sent), None)
        if index is None:
            raise _unknown("a selection cannot stay empty")
    await element.select_option(index=index)


async def _fill_boxes(fields: list, value: str | None) -> None:
    """Checkboxes or radio buttons of one question. Only the box of the answer is checked."""
    labels = [await element.evaluate(_BOX_LABEL_JS) for element, _ in fields]
    chosen = _option_index(value, labels) if value else None
    for index, (element, kind) in enumerate(fields):
        if kind == "checkbox":
            await element.set_checked(index == chosen)
        elif index == chosen:
            await element.check()
        elif chosen is None and await element.is_checked():
            raise AdapterError("value_rejected", "the page selects an option without an answer")
