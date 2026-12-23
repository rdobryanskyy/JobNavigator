"""Personio adapter. It reads a form from the job page with one GET, without a browser. It
fills and sends the form in a browser page of the caller (page_form.py).

All page markers come from invented pages: form#application-form, #application-confirmation,
aria-invalid="true" and the consent checkboxes consents[<id>]. A person must check them on a
real form before "personio" goes into CONFIRMED_SYSTEMS.

All text of the page is untrusted data. It controls nothing (AC-28). An unknown structure or a
field that a person cannot see stops the action; the adapter does not guess (ADR-0005).
"""
import re
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup, NavigableString

from backend.apply.adapters.base import AdapterError
from backend.apply.adapters.page_form import (
    BOX_TYPES,
    CAPTCHA,
    NOT_SENT_TYPES,
    SELECT_CONTROLS,
    TEXT_TYPES,
    Markers,
    PageFormAdapter,
    require_page,
    unknown,
)
from backend.apply.domain.shapes import FormConsent, FormQuestion, FormStructure
from backend.scraper._shared.bot_wall import is_bot_wall

_HOST_RE = re.compile(r"[a-z0-9-]+\.jobs\.personio\.(?:de|com)")
_JOB_PATH_RE = re.compile(r"/job/([0-9]+)/?")
_LANGUAGE_RE = re.compile(r"[a-z]{2}")

_MARKERS = Markers(form_id="application-form", confirmation_id="application-confirmation",
                   consent_prefix="consents[")
_CONSENT_RE = re.compile(r"consents\[([^\[\]]+)\]")
_RESULT_TIMEOUT_MS = 10_000

# Inline styles that hide a field from a person. The read has no browser and sees no style sheet.
_HIDDEN_STYLE_RE = re.compile(
    r"display:none|visibility:hidden|opacity:0(?![.\d])|clip:rect\(0|clip-path:inset\((?:50|100)%")
_NO_SIZE_RE = re.compile(r"(?:^|;)(?:max-)?(?:height|width):[01](?:px)?(?:;|$)")   # with a clip
_TAKEN_OUT_RE = re.compile(r"position:(?:absolute|fixed)")  # hidden only with a far offset
_FAR_OFFSET_RE = re.compile(r"(?:left|top|right):(?:-\d{3}|\d{4})")
# The observer gives the part of the field that stays after the clips of all parents. A field
# to the right of the page is hidden too: a person does not scroll there.
_SHOWN_JS = """async field => {
    if (!field.checkVisibility({opacityProperty: true, visibilityProperty: true})) return false;
    field.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
    const box = field.getBoundingClientRect();
    const left = box.left + window.scrollX;
    if (left >= document.documentElement.clientWidth || left + box.width <= 0) return false;
    const {clip, clipPath} = getComputedStyle(field);
    if (clip !== 'auto' || clipPath !== 'none') return false;
    const seen = await new Promise(resolve => new IntersectionObserver((entries, observer) => {
        observer.disconnect();
        resolve(entries[0].intersectionRect);
    }).observe(field));
    return seen.width >= 4 && seen.height >= 4;
}"""
# A mandatory mark that a person sees: "Telefon *", "Telefon (Pflichtfeld)"
_MANDATORY_RE = re.compile(
    r"^\*|\*$|\((?:pflichtfeld|pflichtangabe|erforderlich|required|mandatory)\)$", re.IGNORECASE)


class PersonioAdapter(PageFormAdapter):
    system = "personio"
    markers = _MARKERS

    def _result_timeout_ms(self) -> int:
        return _RESULT_TIMEOUT_MS

    async def _read_form(self, url: str) -> FormStructure:
        response, body = await self._get(_job_url(url))
        page = body.decode("utf-8", errors="replace")
        if response.status_code != 200 or not body.strip():
            require_page(response, body, page)
        return _form_structure(page)

    async def _require_same_fields(self, page, content) -> dict[str, list]:
        """Also: a person can see each field. A hidden field can be a trap for programs."""
        controls = await super()._require_same_fields(page, content)
        for fields in controls.values():
            for element, _ in fields:
                if not await element.evaluate(_SHOWN_JS):
                    raise unknown("a field of the form is hidden")
        return controls


def _job_url(url: str) -> str:
    """The address of the job page. Only https, a company host and the language parameter."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""
    except ValueError:
        raise AdapterError("channel_unsupported", "the URL is not valid") from None
    if parsed.scheme != "https" or not _HOST_RE.fullmatch(host):
        raise AdapterError("channel_unsupported", "not a Personio form URL")
    match = _JOB_PATH_RE.fullmatch(parsed.path)
    if not match:
        raise AdapterError("form_unreadable", "the URL does not name a job")
    language = parse_qs(parsed.query).get("language", [""])[0]
    query = f"?language={language}" if _LANGUAGE_RE.fullmatch(language) else ""
    return f"https://{host}/job/{match[1]}{query}"


def _form_structure(page: str) -> FormStructure:
    soup = BeautifulSoup(page, "html.parser")
    if is_bot_wall(page) or soup.select(CAPTCHA):
        raise AdapterError("captcha_required")
    if soup.select("input[type=password i]"):
        raise AdapterError("login_required")
    if len(soup.select(f"form{_MARKERS.form}")) != 1:
        raise unknown("the page has no application form")

    groups: dict[str, list] = {}  # name -> fields, in the order of the page
    for field in soup.select(_MARKERS.controls):
        name, kind = field.get("name"), _kind(field)
        if kind == "hidden":
            _require_no_hidden_consent(field)
        elif name and kind not in NOT_SENT_TYPES:
            if _is_hidden(field):
                raise unknown("a field of the form is hidden")
            groups.setdefault(name, []).append(field)

    questions: list[FormQuestion] = []
    consents: list[FormConsent] = []
    for name, fields in groups.items():
        if name.startswith(_MARKERS.consent_prefix):
            consents.append(_consent(soup, name, fields))
        else:
            questions.append(_question(soup, name, fields))
    if not questions:
        raise AdapterError("form_unreadable", "the form has no questions")
    return {"questions": questions, "consents": consents}


def _kind(field) -> str:
    """The type of a field, with the same names as the browser gives."""
    if field.name == "textarea":
        return "textarea"
    if field.name == "select":
        return "select-multiple" if field.has_attr("multiple") else "select-one"
    return (field.get("type") or "text").lower()


def _is_hidden(field) -> bool:
    """True if the field or a parent of it has a mark or an inline style that hides it."""
    for node in (field, *field.parents):
        style = "".join(node.get("style", "").lower().split())
        if node.has_attr("hidden") or _HIDDEN_STYLE_RE.search(style):
            return True
        if "overflow:hidden" in style and _NO_SIZE_RE.search(style):
            return True
        if _TAKEN_OUT_RE.search(style) and _FAR_OFFSET_RE.search(style):
            return True
    return False


def _require_no_hidden_consent(field) -> None:
    """The "0" of a hidden field belongs to a checkbox that is not checked."""
    if ((field.get("name") or "").startswith(_MARKERS.consent_prefix)
            and field.get("value", "") not in ("", "0", "false")):
        raise unknown("the form gives a consent in a hidden field")


def _plain_text(node) -> str:
    """The text of a label or legend, without the text of the fields in it."""
    if node is None:
        return ""
    return " ".join("".join(
        text for text in node.find_all(string=True)
        if type(text) is NavigableString and not text.find_parent(["select", "textarea"])).split())


def _own_label(soup, field) -> str:
    label = soup.find("label", attrs={"for": field["id"]}) if field.get("id") else None
    label = label or field.find_parent("label")
    return _plain_text(label) or (field.get("aria-label") or "").strip()


def _is_marked_required(field, text: str) -> bool:
    """`text` is the label or legend: a page can show the mark and have no attribute."""
    groups = field.find_parents(lambda node: node.name == "fieldset"
                                or node.get("role") in ("group", "radiogroup"))
    return (field.has_attr("required") or bool(_MANDATORY_RE.search(text))
            or any(node.get("aria-required") == "true" for node in (field, *groups)))


def _has_other_fields(group, name: str) -> bool:
    """True if the fieldset has a second question. Its legend is then not the text of one."""
    return any(field.get("name") not in (None, "", name) and _kind(field) not in NOT_SENT_TYPES
               for field in group.find_all(["input", "select", "textarea"]))


def _consent(soup, name: str, fields: list) -> FormConsent:
    match = _CONSENT_RE.fullmatch(name)
    text = _own_label(soup, fields[0])
    if not match or len(fields) != 1 or _kind(fields[0]) != "checkbox" or not text:
        raise unknown("a consent is not clear")
    required = None  # no mark: not clear (AC-13)
    if _is_marked_required(fields[0], text):
        required = True
    elif fields[0].get("aria-required") == "false":
        required = False
    return {"consent_id": match[1], "text": text, "required": required}


def _question(soup, name: str, fields: list) -> FormQuestion:
    first, kind = fields[0], _kind(fields[0])
    if kind not in (*TEXT_TYPES, *SELECT_CONTROLS, *BOX_TYPES, "file"):
        raise unknown("the type of a field is not known")
    if len(fields) != 1 and (kind not in BOX_TYPES or any(_kind(f) != kind for f in fields)):
        raise unknown("two fields have the same name")

    group = first.find_parent("fieldset") if kind in BOX_TYPES else None
    if group is not None:
        if _has_other_fields(group, name):
            raise unknown("a group has two questions")
        text = _plain_text(group.find("legend"))
    else:
        text = _own_label(soup, first) if len(fields) == 1 else ""
    if not text:
        raise unknown("a field has no label")

    options = []
    if kind in BOX_TYPES:
        options = [_own_label(soup, field) for field in fields]
    elif kind in SELECT_CONTROLS:
        options = [" ".join(option.get_text().split()) for option in first.find_all("option")
                   if option.get("value", option.get_text().strip())]
    if kind in (*BOX_TYPES, *SELECT_CONTROLS) and not (options and all(options)):
        raise unknown("a selection has no options")
    return {"question_id": name, "text": text, "options": options,
            "required": any(_is_marked_required(field, text) for field in fields)}
