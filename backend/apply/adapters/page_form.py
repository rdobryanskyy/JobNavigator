"""The parts that the adapters share: one GET, and the actions in a browser page of the
caller. An adapter gives the markers of its form. It reads a form by itself.

All text of the answer and of the page is untrusted data. It controls nothing (AC-28). An
unknown structure stops the action; the adapter does not guess (ADR-0005).
"""
import html
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from playwright.async_api import Error as PlaywrightError

from backend.apply.adapters.base import Adapter, AdapterError
from backend.apply.domain.questions import match_option
from backend.apply.domain.text import normalize_text
from backend.scraper._shared.bot_wall import is_bot_wall

_TIMEOUT_SECONDS = 20
_MAX_BYTES = 2 * 1024 * 1024

_CAPTCHA_RE = re.compile(r"g-recaptcha|h-captcha|cf-turnstile", re.IGNORECASE)
_PASSWORD_RE = re.compile(r"""type=["']?password""", re.IGNORECASE)
_LOGIN_PATH_RE = re.compile(r"\b(?:sign|log)[-_]?in\b", re.IGNORECASE)

CAPTCHA = '.g-recaptcha, .h-captcha, .cf-turnstile, iframe[src*="captcha"]'
NOT_SENT_TYPES = ("hidden", "submit", "button", "reset", "image")
TEXT_TYPES = ("text", "email", "tel", "url", "number", "date", "search", "textarea")
SELECT_CONTROLS = ("select-one", "select-multiple")
BOX_TYPES = ("checkbox", "radio")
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


@dataclass(frozen=True)
class Markers:
    """The parts of a form page that differ between the systems."""

    form_id: str
    confirmation_id: str
    consent_prefix: str  # the field of a consent is "<prefix><consent_id>]"

    @property
    def form(self) -> str:
        return f"#{self.form_id}"

    @property
    def controls(self) -> str:
        return (f"{self.form} :is(input, select, textarea), "
                f":is(input, select, textarea)[form={self.form_id}]")

    @property
    def buttons(self) -> str:
        return f"{self.form} :is(button:not([type]), button[type=submit], input[type=submit])"

    @property
    def marked(self) -> str:
        return f'{self.form} [aria-invalid="true"]'

    @property
    def confirmation(self) -> str:
        return f"html:not(:has({self.form})) #{self.confirmation_id}"

    def consent_name(self, consent_id: str) -> str:
        return f"{self.consent_prefix}{consent_id}]"


class PageFormAdapter(Adapter):
    """An adapter that fills and sends the form in a browser page."""

    markers: Markers

    def _result_timeout_ms(self) -> int:
        """The wait for the result of the click."""
        raise NotImplementedError

    async def _require_same_fields(self, page, content) -> dict[str, list]:
        """A system adapter can examine more than the names of the fields."""
        return await require_same_fields(page, content, self.markers)

    async def _fill(self, page, content):
        """Fill the form with the approved content. It does not click."""
        try:
            await _keep_data_on_the_form_host(page)
            await _require_no_obstacle(page)
            await _require_form(page, self.markers)
            await _fill_form(page, content, self._require_same_fields, self.markers)
        except PlaywrightError as error:
            raise AdapterError("technical_failure", type(error).__name__) from error

    async def _submit(self, page):
        """One click. After the click, only `recognize_confirmation` gives the result."""
        try:
            await _keep_data_on_the_form_host(page)
            await _require_no_obstacle(page)
            button = await _require_form(page, self.markers)
            if not await page.eval_on_selector(self.markers.form, "form => form.checkValidity()"):
                raise AdapterError("value_rejected", "the form has a field that is not valid")
            if await page.locator(self.markers.marked).count():  # after the click, a mark is always new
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
        marked = page.locator(self.markers.marked)
        confirmation = page.locator(self.markers.confirmation)
        try:
            await confirmation.or_(marked).first.wait_for(
                state="attached", timeout=self._result_timeout_ms())
            await page.wait_for_load_state()  # a form page that is not complete has no form yet
            if await marked.count():
                raise AdapterError("value_rejected", "the form marks a field")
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


def _asks_for_login(response: httpx.Response) -> bool:
    """A redirect to a login page. Only the path counts, not the host or the query."""
    if not response.is_redirect:
        return False
    try:
        path = urlparse(response.headers.get("location", "")).path
    except ValueError:
        return False
    return bool(_LOGIN_PATH_RE.search(path))


def require_page(response: httpx.Response, body: bytes, page: str) -> None:
    """Stop for an answer that is not the content of a form, with its reason (AC-10).

    `page` is the text to examine for an obstacle. It is empty for an answer that is data.
    """
    status = response.status_code
    if is_bot_wall(page) or _CAPTCHA_RE.search(page):
        raise AdapterError("captcha_required")
    if status == 401 or _PASSWORD_RE.search(page) or _asks_for_login(response):
        raise AdapterError("login_required")
    if status == 429 or status >= 500:
        raise AdapterError("technical_failure", f"HTTP {status}")
    if status != 200 or not body.strip():
        raise AdapterError("form_unreadable", f"HTTP {status}")


def unknown(detail: str) -> AdapterError:
    return AdapterError("form_structure_unknown", detail)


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
    if await page.locator(CAPTCHA).count() or is_bot_wall(await page.content()):
        raise AdapterError("captcha_required")
    if await page.locator("input[type=password]").count():
        raise AdapterError("login_required")


async def _require_form(page, markers: Markers):
    """The one submit button of the application form. The form must send to its own host."""
    buttons = await page.query_selector_all(markers.buttons)
    if await page.locator(markers.form).count() != 1 or len(buttons) != 1:
        raise unknown("the page has no application form with one submit button")
    targets = await buttons[0].evaluate("""button => [
        button.form.getAttribute('action'), button.getAttribute('formaction')
    ].filter(Boolean).map(target => new URL(target, document.baseURI).href)""")
    if any(_origin(target) != _origin(page.url) for target in targets):
        raise unknown("the form sends to a different host")
    return buttons[0]


async def _controls(page, markers: Markers) -> dict[str, list]:
    """name -> [(element, type)] of all fields that the form can send."""
    controls: dict[str, list] = {}
    for element in await page.query_selector_all(markers.controls):
        name, kind = await element.evaluate("field => [field.getAttribute('name'), field.type]")
        if name and kind not in NOT_SENT_TYPES:
            controls.setdefault(name, []).append((element, kind))
    return controls


async def require_same_fields(page, content, markers: Markers) -> dict[str, list]:
    """The fields of the page are those of the content. A difference is a changed form."""
    controls = await _controls(page, markers)
    expected = {question["question_id"] for question in content["questions"]}
    expected |= {markers.consent_name(consent["consent_id"]) for consent in content["consents"]}
    if set(controls) != expected or not set(content["files"]) <= expected:
        raise unknown("the fields of the form are not those of the content")
    # The "0" of a hidden field belongs to a checkbox that is not checked
    if await page.eval_on_selector(markers.form, """(form, prefix) => Array.from(form.elements).some(field =>
            field.type === 'hidden' && (field.name || '').startsWith(prefix)
            && !['', '0', 'false'].includes(field.value))""", markers.consent_prefix):
        raise unknown("the form gives a consent in a hidden field")
    return controls


async def _option_labels(fields: list) -> list[str]:
    """The options of the page. An option with an empty value is not an answer."""
    element, kind = fields[0]
    if kind in SELECT_CONTROLS:
        return [label for label, sent in await element.evaluate(_OPTIONS_JS) if sent]
    if kind in BOX_TYPES:
        return [await box.evaluate(_BOX_LABEL_JS) for box, _ in fields]
    return []


async def _require_same_question(fields: list, question: dict) -> None:
    """The same field name can get a new text, and then the approved answer is wrong (AC-03)."""
    element, kind = fields[0]
    label = await element.evaluate(_LABEL_JS)
    if kind != "file" and normalize_text(label) != normalize_text(question["text"]):
        raise unknown("the text of a question changed")
    shown = sorted(map(normalize_text, await _option_labels(fields)))
    if shown != sorted(map(normalize_text, question["options"])):
        raise unknown("the options of a question changed")


async def _fill_form(page, content, same_fields, markers: Markers) -> None:
    controls = await same_fields(page, content)
    for question in content["questions"]:
        fields = controls[question["question_id"]]
        file = content["files"].get(question["question_id"])
        if question["required"] and not (question["value"] or file):
            raise AdapterError("value_rejected", "a mandatory question has no answer")
        await _require_same_question(fields, question)
        await _fill_question(fields, question, file)
    for consent in content["consents"]:  # an unchecked consent stays empty (AC-24)
        for element, kind in controls[markers.consent_name(consent["consent_id"])]:
            if kind != "checkbox":
                raise unknown("a consent is not a checkbox")
            await element.set_checked(consent["accepted"] is True)
    # A script of the page can add a field, or change one that is already complete
    await _require_values(await same_fields(page, content), content, markers)
    if not await page.eval_on_selector(markers.form, "form => form.checkValidity()"):
        raise AdapterError("value_rejected", "the form has a field that is not valid")


async def _require_values(controls: dict, content, markers: Markers) -> None:
    """Each field has the approved value at the end."""
    for question in content["questions"]:
        file = content["files"].get(question["question_id"])
        if not await _has_value(controls[question["question_id"]], question, file):
            raise AdapterError("value_rejected", "the page changed an answer")
    for consent in content["consents"]:
        for element, _ in controls[markers.consent_name(consent["consent_id"])]:
            if await element.is_checked() != (consent["accepted"] is True):
                raise AdapterError("value_rejected", "the page changed a consent")


async def _has_value(fields: list, question: dict, file: bytes | None) -> bool:
    element, kind = fields[0]
    value = question["value"]
    if kind == "file":
        files = await element.evaluate("field => Array.from(field.files, f => [f.name, f.size])")
        return files == ([[f"{question['question_id']}.pdf", len(file)]] if file else [])
    if kind in SELECT_CONTROLS:
        chosen = await element.evaluate(
            "select => Array.from(select.selectedOptions).filter(o => o.value).map(o => o.text.trim())")
    elif kind in BOX_TYPES:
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
        raise unknown("a file has no file field")
    elif kind in BOX_TYPES:
        await _fill_boxes(fields, value)
    elif len(fields) != 1:
        raise unknown("two fields have the same name")
    elif kind in SELECT_CONTROLS:
        await _fill_select(element, kind, value)
    elif kind in TEXT_TYPES:
        await _fill_text(element, value)
    else:
        raise unknown("the type of a field is not known")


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
            raise unknown("a selection cannot stay empty")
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
