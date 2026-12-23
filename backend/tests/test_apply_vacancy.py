"""T16: the source of the vacancy text for the preparation and the worker (AC-05, AC-06).

Contract of backend.apply.vacancy:
  async read_vacancy(form_url) -> ("open", text), ("closed", None) or ("unknown", None)
All pages are invented. No request leaves the machine.
"""
import html
import importlib

import httpx
import pytest

from backend.apply.domain.text import normalize_text
from backend.tests.apply_preparation_harness import (
    CAREER_URL, GH_URL, Setup, install_web, preparation,
)

_GH_API = "https://boards-api.greenhouse.io/v1/boards/acme-test/jobs/1234567"
_BODY = ("Your tasks: you build and run invented interfaces for invented customers. "
         "Your profile: you have experience with Python. We offer 30 days of vacation.")


def _vacancy():
    return importlib.import_module("backend.apply.vacancy")


@pytest.fixture
def web(monkeypatch):
    return install_web(monkeypatch)


def _page(body=_BODY, *, date="01.12.2026", number="12345"):
    return (f"<html><body><main><h1>Backend Developer</h1><p>Posted on {date}</p>"
            f"<p>Job ID: {number}</p><p>{body}</p></main></body></html>")


def _other_layout(body=_BODY):
    words = body.split(". ")
    items = "".join(f"<li>\n   {part.upper()}.   </li>" for part in words)
    return ("<html><body><div class='x'><div><h2>BACKEND   DEVELOPER</h2></div>"
            "<span>Posted on 20.12.2026</span> <div>Job ID: 98765</div>"
            f"<ul>{items}</ul></div></body></html>")


def _greenhouse(web, body=_BODY, status=200):
    web.pages[_GH_API] = (status, {"id": 1234567, "title": "Backend Developer",
                                   "absolute_url": GH_URL,
                                   "content": html.escape(f"<p>{body}</p>")})
    web.pages[GH_URL] = (status, _page(body))


async def test_an_open_career_page_gives_its_text(web):
    web.pages[CAREER_URL] = (200, _page())

    state, text = await _vacancy().read_vacancy(CAREER_URL)

    assert state == "open"
    assert normalize_text(_BODY) in normalize_text(text)


async def test_a_greenhouse_vacancy_gives_its_text(web):
    _greenhouse(web)

    state, text = await _vacancy().read_vacancy(GH_URL)

    assert state == "open"
    assert normalize_text(_BODY) in normalize_text(text)


async def test_the_state_and_the_text_come_from_one_reply(web, monkeypatch):
    """A second request can get a bot check, and its text is not the vacancy."""
    web.pages[CAREER_URL] = (200, _page())
    handle = web.handle

    async def one_time(request):
        response = await handle(request)
        web.pages[CAREER_URL] = (200, "Just a moment... Checking your browser")
        return response

    monkeypatch.setattr(web, "handle", one_time)

    state, text = await _vacancy().read_vacancy(CAREER_URL)

    assert state == "open" and normalize_text(_BODY) in normalize_text(text)
    assert web.requests == [CAREER_URL]


async def test_greenhouse_without_its_api_is_unknown(web):
    """The text of the page is a different text, so it would look like a change."""
    _greenhouse(web)
    web.pages[_GH_API] = (503, "busy")

    assert await _vacancy().read_vacancy(GH_URL) == ("unknown", None)


async def test_a_new_location_of_a_greenhouse_vacancy_is_a_change(web):
    texts = []
    for location in ("Berlin", "München"):
        _greenhouse(web)
        web.pages[_GH_API][1]["location"] = {"name": location}
        texts.append((await _vacancy().read_vacancy(GH_URL))[1])

    assert normalize_text(texts[0]) != normalize_text(texts[1])


async def test_date_number_layout_and_case_are_no_change(web):
    read = _vacancy().read_vacancy
    web.pages[CAREER_URL] = (200, _page())
    first = await read(CAREER_URL)
    web.pages[CAREER_URL] = (200, _other_layout())
    second = await read(CAREER_URL)

    assert first[0] == second[0] == "open"
    assert normalize_text(first[1]) == normalize_text(second[1])


async def test_one_changed_word_is_a_change(web):
    read = _vacancy().read_vacancy
    web.pages[CAREER_URL] = (200, _page())
    first = await read(CAREER_URL)
    web.pages[CAREER_URL] = (200, _page(_BODY.replace("Python", "Java")))
    second = await read(CAREER_URL)

    assert normalize_text(first[1]) != normalize_text(second[1])


@pytest.mark.parametrize("page", [(404, "Not Found"), (410, "Gone"),
                                  (200, _page("This position has been filled. " + _BODY))])
async def test_a_closed_vacancy(web, page):
    web.pages[CAREER_URL] = page

    assert await _vacancy().read_vacancy(CAREER_URL) == ("closed", None)


async def test_a_removed_greenhouse_job_is_closed(web):
    web.pages[_GH_API] = (404, {"status": 404, "error": "Job not found"})

    assert await _vacancy().read_vacancy(GH_URL) == ("closed", None)


@pytest.mark.parametrize("page", [
    (500, "error"), (503, "busy"), (429, "slow down"),
    (200, ""), (200, "<html><body></body></html>"),
    (200, "<html><head><title>Just a moment...</title></head><body>"
          "Checking your browser before accessing the site.</body></html>"),
    httpx.ConnectError("refused"), httpx.ReadTimeout("too slow")],
    ids=["500", "503", "429", "empty", "no_text", "bot_wall", "no_connection", "timeout"])
async def test_a_failure_or_an_empty_page_is_unknown(web, page):
    web.pages[CAREER_URL] = page

    assert await _vacancy().read_vacancy(CAREER_URL) == ("unknown", None)


@pytest.mark.parametrize("url", ["http://127.0.0.1:9/job", CAREER_URL])
async def test_a_private_address_gets_no_request(web, url):
    web.pages[CAREER_URL] = (302, "", {"location": "http://127.0.0.1:9/job"})

    assert await _vacancy().read_vacancy(url) == ("unknown", None)

    assert not [u for u in web.requests if "127.0.0.1" in u]


async def test_preparation_and_worker_get_an_equal_text(test_db, monkeypatch):
    setup = Setup(test_db, monkeypatch)
    _greenhouse(setup.web)
    package_id = await setup.request()
    setup.finish_read(package_id)

    await preparation().continue_preparation(test_db, package_id, render=setup.render)

    assert setup.package(package_id).status == "ready"
    state, text = await _vacancy().read_vacancy(GH_URL)
    assert state == "open"
    assert setup.copies(package_id)[-1].job_text == normalize_text(text) != ""


def test_worker_main_gives_the_source_of_the_vacancy_text(monkeypatch):
    from backend.apply import worker

    given = {}

    async def no_run(_worker):
        return True

    monkeypatch.setattr(worker, "Worker", lambda lock, **kw: given.update(kw))
    monkeypatch.setattr(worker, "serve", no_run)
    monkeypatch.setattr(worker.logging, "basicConfig", lambda **_kw: None)

    with pytest.raises(SystemExit):
        worker.main()

    assert given.get("read_vacancy") is _vacancy().read_vacancy
