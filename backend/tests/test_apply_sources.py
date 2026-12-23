"""automatic-application T13: Employer Form and trusted sources (AC-11, AC-13, AC-19, AC-35-37).

The interface of backend/apply/sources.py that these tests set:

- `await check_form_url(url) -> str`; FormUrlNotAllowed for a link that must not be used.
- `await employer_form(db, job, *, form_url=None, company=None)` gives an object with
  `form_url`, `form_source` (career_page, pasted, import, None), `company_id` and `company`.
- `check_source(db, job, form)` gives an object with `company` (None: unknown employer) and
  `trusted`: the `company` and `source_trusted` values of UnattendedCheck.
- `cv_hash(resume)`, `confirm_master_cv(db, resume_id, content_hash)`, `master_cv(db)`.
- `company_hash(company)`, `confirm_company(db, company_id, content_hash)`,
  `is_company_confirmed(company)`.
- A confirmation gives the row, or None if the account has no such row. ContentChanged: the
  content is not what the Job Seeker saw.

No test does a network request: DNS and the HTTP transport are replaced.
"""
import asyncio
import importlib
import logging
import re
import socket
import uuid
from pathlib import Path

import httpx
import pytest

from backend.accounts.context import use_account
from backend.models.db import Account, Company, Resume
from backend.scraper._shared.link_kinds import link_kind
from backend.scraper.sources import german_boards
from backend.tests.apply_fixtures import make_job

PUBLIC_IP = "93.184.216.34"
CAREER_URL = "https://careers.example.test"
FORM_URL = "https://careers.example.test/jobs/backend-developer"
PASTED_URL = "https://jobs.example.test/apply/1"
STEPSTONE_URL = "https://www.stepstone.de/stellenangebote--Developer--123-inline.html"
NOT_BOARDS = {"google.com"}   # google_careers reads the career site of an employer

DESCRIPTION = """Backend Developer (m/w/d)

Example GmbH develops software for fleet management. We are looking for a developer who
builds and operates our services together with a team of six people in Berlin.

Your tasks:
- Design and develop REST APIs in Python
- Operate PostgreSQL databases
- Review the code of your colleagues

Your profile:
- Three years of experience with Python
- Good German and English language skills

We offer flexible working hours and thirty days of vacation."""

SITE_MENU = "\n".join([
    "Zum Inhalt springen", "Startseite", "Jobs", "Jobsuche", "Arbeitgeber", "Karriere",
    "Ratgeber", "Gehaltsvergleich", "Lebenslauf", "Anmelden", "Registrieren",
    "Stellenanzeige schalten", "Für Unternehmen", "Produkte", "Preise", "Über uns",
    "Presse", "Kontakt", "Hilfe", "FAQ", "Newsletter", "Impressum", "Datenschutz", "AGB",
    "Cookie-Einstellungen", "Sitemap", "Barrierefreiheit", "Facebook", "Instagram",
    "LinkedIn", "Xing", "Deutsch", "English",
])


@pytest.fixture
def sources():
    return importlib.import_module("backend.apply.sources")


@pytest.fixture
def db(test_db):
    return test_db


@pytest.fixture
def member(db):
    account = Account(name="Partner", role="member")
    db.add(account)
    db.commit()
    return account.id


class Net:
    """Fake DNS and HTTP. `dns[host]` is a list of answers, one for each lookup."""

    def __init__(self):
        self.dns, self.redirects, self.requests = {}, {}, []

    def resolve(self, host, *args, **kwargs):
        answers = self.dns.get(host.lower().rstrip("."), [PUBLIC_IP])
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))
                for ip in ([answer] if isinstance(answer, str) else answer)]

    def respond(self, request):
        host = request.headers["host"].split(":")[0].lower()
        self.requests.append((request.url.host, host, request.url.path))
        location = self.redirects.get((host, request.url.path))
        if location:
            return httpx.Response(302, headers={"location": location})
        return httpx.Response(200, text="<form></form>")


@pytest.fixture(autouse=True)
def net(monkeypatch):
    fake = Net()

    async def handle_async(_self, request):
        return fake.respond(request)

    monkeypatch.setattr(socket, "getaddrinfo", fake.resolve)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle_async)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _s, r: fake.respond(r))
    return fake


def _save(db, row):
    db.add(row)
    db.commit()
    return row


def _company(db, name="Example GmbH", urls=(CAREER_URL,)):
    return _save(db, Company(name=name, scrape_urls=list(urls)))


def _confirmed(db, sources, **kw):
    company = _company(db, **kw)
    assert sources.confirm_company(db, company.id, sources.company_hash(company)) is not None
    db.commit()
    return company


def _career_job(db, **kw):
    values = dict(company="Example GmbH", source="direct", url=FORM_URL, description=DESCRIPTION)
    return make_job(db, **{**values, **kw})


def _form(sources, db, job, **kw):
    return asyncio.run(sources.employer_form(db, job, **kw))


def _check(sources, db, job, **kw):
    return sources.check_source(db, job, _form(sources, db, job, **kw))


def _resume(db, **kw):
    values = dict(name="Test CV", is_base=True,
                  json_data={"summary": "Developer", "skills": {"Python": "3 years"}})
    return _save(db, Resume(**{**values, **kw}))


def _confirm_cv(db, sources, resume):
    row = sources.confirm_master_cv(db, resume.id, sources.cv_hash(resume))
    db.commit()
    return row


# ── Job board hosts ──────────────────────────────────────────────────────────

def _german_board_hosts():
    text = Path(german_boards.__file__).read_text(encoding="utf-8")
    hosts = {h.lower().removeprefix("www.") for h in re.findall(r"https?://([\w.-]+)", text)}
    return sorted(hosts - NOT_BOARDS)


def test_each_german_board_of_the_source_module_is_a_board():
    hosts = _german_board_hosts()
    assert len(hosts) >= 25, "the module no longer holds the board links: change this test"
    direct = [h for h in hosts if link_kind(f"https://www.{h}/jobs/backend-1", None) != "board"]
    assert direct == []


@pytest.mark.parametrize("url", [
    "https://de.jooble.org/desc/1", "https://www.adzuna.de/details/1",
    "https://de.talent.com/view?id=1", "https://joblift.de/job/1",
    "https://www.glassdoor.de/job/1", "https://www.glassdoor.co.uk/job/1",
    "https://www.monster.de/job/1", "https://www.monster.at/job/1",
    "https://www.stepstone.at/job/1", "https://www.stepstone.be/job/1",
    "https://www.adzuna.com/details/1", "https://www.adzuna.co.uk/details/1",
    "https://jobs.meinestadt.de/berlin/1",
])
def test_other_aggregators_are_boards(url):
    assert link_kind(url, None) == "board"


@pytest.mark.parametrize("url", [
    "https://www.kimeta.de/stellenangebot/1", "https://www.metajob.de/job/1",
])
def test_an_aggregator_with_a_link_to_an_external_form(url):
    assert link_kind(url, None) == "board"
    assert link_kind(url, FORM_URL) == "direct"
    assert link_kind(url, STEPSTONE_URL) == "board"


@pytest.mark.parametrize("url", [
    "https://www.google.com/about/careers/applications/jobs/results/123456789-developer",
    "https://myjobs.example.test/1", "https://careers.example-jobs.de/1",
])
def test_employer_links_stay_direct(url):
    assert link_kind(url, None) == "direct"


# ── Pasted link (AC-37) ──────────────────────────────────────────────────────

def test_a_public_employer_form_link_passes(sources):
    assert asyncio.run(sources.check_form_url(PASTED_URL)) == PASTED_URL


def _refused(sources, url):
    with pytest.raises(sources.FormUrlNotAllowed):
        asyncio.run(sources.check_form_url(url))


@pytest.mark.parametrize("url", [
    "", "jobs.example.test/apply", "ftp://jobs.example.test/apply", "file:///etc/passwd",
    "javascript:alert(1)", "mailto:jobs@example.test",
    "https://user:secret@jobs.example.test/apply", "https://user@jobs.example.test/apply",
    "https://www.linkedin.com@jobs.example.test/apply",
])
def test_a_link_with_a_bad_scheme_or_user_info_is_refused(sources, net, url):
    _refused(sources, url)
    assert net.requests == []


@pytest.mark.parametrize("url", [
    STEPSTONE_URL, "https://WWW.STEPSTONE.DE/job/1", "https://www.stepstone.de./job/1",
    "https://de.indeed.com/viewjob?jk=1", "https://jobs.xing.com/job/1",
    "https://LinkedIn.Com./jobs/view/1", "https://www.karrieresprung.de/jobs/1/apply",
    "https://www.arbeitsagentur.de/jobsuche/jobdetail/1", "https://www.glassdoor.de/job/1",
    "https://www.monster.de/job/1", "https://www.stepstone.at/x",
])
def test_a_job_board_link_is_refused_without_a_request(sources, net, url):
    _refused(sources, url)
    assert net.requests == []


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/apply", "http://localhost/apply", "http://[::1]/apply",
    "http://169.254.169.254/latest/meta-data", "http://2130706433/apply",
    "https://internal.example.test/apply",
])
def test_a_private_address_is_refused(sources, net, url):
    net.dns["localhost"] = ["127.0.0.1"]
    net.dns["internal.example.test"] = ["10.0.0.5"]
    _refused(sources, url)
    assert net.requests == []


@pytest.mark.parametrize("target", [
    "http://127.0.0.1/admin", "https://internal.example.test/apply",
    "https://www.indeed.com/viewjob?jk=1", "https://WWW.StepStone.de./job/1",
    "https://www.karrieresprung.de/jobs/1/apply", "http://[bad/",
])
def test_a_redirect_to_a_refused_address_is_refused(sources, net, target):
    net.dns["internal.example.test"] = ["192.168.1.10"]
    net.redirects[("jobs.example.test", "/apply/1")] = target
    _refused(sources, PASTED_URL)
    assert all(ip == PUBLIC_IP for ip, _, _ in net.requests)
    assert not [r for r in net.requests if "karrieresprung" in r[1]], "robots.txt forbids it"


def test_a_dns_answer_that_changes_is_refused(sources, net):
    net.dns["jobs.example.test"] = [PUBLIC_IP, "127.0.0.1"]
    net.redirects[("jobs.example.test", "/apply/1")] = "https://jobs.example.test/apply/2"
    _refused(sources, PASTED_URL)
    assert all(ip == PUBLIC_IP for ip, _, _ in net.requests)


def test_a_dns_answer_with_one_private_address_is_refused(sources, net):
    net.dns["jobs.example.test"] = [[PUBLIC_IP, "127.0.0.1"]]
    _refused(sources, PASTED_URL)


# ── Employer Form (AC-11, AC-37) ─────────────────────────────────────────────

def test_a_career_page_job_has_a_form(sources, db):
    company = _company(db)
    form = _form(sources, db, _career_job(db))
    assert (form.form_url, form.form_source) == (FORM_URL, "career_page")
    assert (form.company_id, form.company) == (company.id, "Example GmbH")


@pytest.mark.parametrize("url", [
    STEPSTONE_URL, "https://www.linkedin.com/jobs/view/4461186967",
    "mailto:jobs@example.test", "http://127.0.0.1/apply", None,
])
def test_a_job_board_or_email_job_has_no_form(sources, db, url):
    job = make_job(db, url=url, source="german_boards", company="Example GmbH")
    form = _form(sources, db, job)
    assert (form.form_url, form.form_source, form.company_id) == (None, None, None)


def test_a_pasted_link_gives_the_form_of_a_board_job(sources, db):
    job = make_job(db, url=STEPSTONE_URL, source="german_boards", company="StepStone")
    form = _form(sources, db, job, form_url=PASTED_URL, company="Example GmbH")
    assert (form.form_url, form.form_source) == (PASTED_URL, "pasted")
    assert (form.company, form.company_id) == ("Example GmbH", None)


def test_a_pasted_board_link_is_refused_for_a_job(sources, db):
    job = make_job(db, url=STEPSTONE_URL, source="german_boards")
    with pytest.raises(sources.FormUrlNotAllowed):
        _form(sources, db, job, form_url=STEPSTONE_URL, company="Example GmbH")


@pytest.mark.parametrize("source", ["manual", "extension"])
def test_an_imported_job_has_an_import_form(sources, db, source):
    _confirmed(db, sources)
    job = _career_job(db, source=source)
    form = _form(sources, db, job)
    assert (form.form_url, form.form_source) == (FORM_URL, "import")
    assert sources.check_source(db, job, form).trusted is False


def test_a_link_of_an_import_does_not_replace_the_link_of_the_career_page(sources, db):
    """mark_duplicate can write `apply_url` of an imported copy into the career page job."""
    _confirmed(db, sources)
    job = _career_job(db, apply_url="https://boards.greenhouse.io/othercorp/jobs/4567890")
    form = _form(sources, db, job)
    assert (form.form_url, form.form_source) == (FORM_URL, "career_page")


def test_a_dns_failure_is_not_a_missing_form(sources, db, monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror(socket.EAI_AGAIN, "try again")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(sources.FormSiteUnavailable):
        _form(sources, db, _career_job(db))
    with pytest.raises(sources.FormSiteUnavailable):
        asyncio.run(sources.check_form_url(PASTED_URL))
    assert issubclass(sources.FormSiteUnavailable, sources.FormUrlNotAllowed)


# ── source_not_trusted (AC-13, AC-36) ────────────────────────────────────────

def test_a_job_of_a_confirmed_career_page_is_trusted(sources, db):
    _confirmed(db, sources)
    check = _check(sources, db, _career_job(db))
    assert (check.company, check.trusted) == ("Example GmbH", True)


def test_a_real_description_with_a_cookie_notice_is_trusted(sources, db):
    _confirmed(db, sources)
    job = _career_job(db, description=COOKIE_NOTICE + "\n" + DESCRIPTION)
    assert _check(sources, db, job).trusted is True


def test_a_company_without_confirmation_is_not_trusted(sources, db):
    _company(db)
    check = _check(sources, db, _career_job(db))
    assert (check.company, check.trusted) == ("Example GmbH", False)


def test_a_company_that_is_not_on_the_companies_screen_is_not_trusted(sources, db):
    assert _check(sources, db, _career_job(db)).trusted is False


@pytest.mark.parametrize("source", [
    None, "", "manual", "extension", "german_boards", "jobspy_indeed", "new_unknown_source",
])
def test_a_missing_or_other_source_is_not_trusted(sources, db, source):
    _confirmed(db, sources)
    assert _check(sources, db, _career_job(db, source=source)).trusted is False


def test_a_pasted_link_is_not_trusted(sources, db):
    _confirmed(db, sources)
    job = _career_job(db)
    check = _check(sources, db, job, form_url=PASTED_URL, company="Example GmbH")
    assert check.trusted is False


def test_a_new_company_name_cancels_the_confirmation(sources, db):
    company = _confirmed(db, sources)
    company.name = "Other GmbH"
    db.commit()
    assert sources.is_company_confirmed(company) is False
    assert _check(sources, db, _career_job(db, company="Other GmbH")).trusted is False
    assert _check(sources, db, _career_job(db, url=FORM_URL + "-2")).trusted is False


@pytest.mark.parametrize("urls", [
    ["https://other.example.test"], [CAREER_URL, "https://other.example.test"], [],
])
def test_new_company_links_cancel_the_confirmation(sources, db, urls):
    company = _confirmed(db, sources)
    company.scrape_urls = urls
    db.commit()
    assert sources.is_company_confirmed(company) is False
    assert _check(sources, db, _career_job(db)).trusted is False


COOKIE_NOTICE = """Wir verwenden Cookies und ähnliche Technologien, um Inhalte zu personalisieren.
Einige davon sind notwendig, andere helfen uns, diese Website und Ihre Erfahrung zu verbessern.
Sie können Ihre Auswahl jederzeit in den Einstellungen ändern. Weitere Informationen finden Sie in
unserer Datenschutzerklärung. Mit einem Klick auf Akzeptieren stimmen Sie der Verarbeitung zu."""
COMPANY_TEXT = """Example GmbH was founded in 1990 and is a family business from Berlin.
Our products are used by many customers in Europe, and we open a new office each year.
We believe in good products, in fair prices and in long relations with our partners."""


@pytest.mark.parametrize("description", [
    None, "", "Jetzt bewerben", SITE_MENU, COOKIE_NOTICE, SITE_MENU + "\n" + COOKIE_NOTICE,
    COMPANY_TEXT, COMPANY_TEXT + "\n" + COOKIE_NOTICE])
def test_a_job_without_a_real_description_is_not_trusted(sources, db, description):
    _confirmed(db, sources)
    check = _check(sources, db, _career_job(db, description=description))
    assert check.trusted is False


@pytest.mark.parametrize("url", [
    "https://www.karrieresprung.de/jobs/backend-developer-1", STEPSTONE_URL,
])
def test_a_board_saved_as_a_company_is_not_trusted(sources, db, url):
    name = "Karrieresprung" if "karriere" in url else "StepStone"
    _confirmed(db, sources, name=name, urls=[url])
    check = _check(sources, db, _career_job(db, company=name, url=url))
    assert (check.company, check.trusted) == (None, False)


def test_the_confirmation_of_another_account_does_not_count(sources, db, member):
    with use_account(member, session=db):
        company = _confirmed(db, sources)
        content_hash = sources.company_hash(company)
    assert sources.confirm_company(db, company.id, content_hash) is None
    assert _check(sources, db, _career_job(db)).trusted is False


# ── employer_unknown (AC-19) ─────────────────────────────────────────────────

@pytest.mark.parametrize("name", [
    None, "", "   ", "Unknown", "GmbH",
    "StepStone", "Stepstone.de", "Indeed", "LinkedIn", "XING", "kimeta", "Karrieresprung",
    "Hays", "Randstad Deutschland", "Michael Page", "Robert Half",
    "Muster Personalberatung GmbH", "Muster Personaldienstleistungen GmbH",
    "Muster Recruiting GmbH", "Muster Personalvermittlung",
    "Adecco", "Manpower GmbH", "GULP", "Brunel GmbH", "FERCHAU GmbH", "Muster Zeitarbeit GmbH",
    "Muster Headhunting", "N/A", "Not specified", "Keine Angabe",
])
def test_an_unknown_employer(sources, db, name):
    if name and name.strip():
        _confirmed(db, sources, name=name)
    check = _check(sources, db, _career_job(db, company=name))
    assert (check.company, check.trusted) == (None, False)


@pytest.mark.parametrize("name", [None, "Indeed", "Hays"])
def test_a_pasted_link_with_an_unknown_employer(sources, db, name):
    job = make_job(db, url=STEPSTONE_URL, source="german_boards", company="StepStone")
    assert _check(sources, db, job, form_url=PASTED_URL, company=name).company is None


# ── Company confirmation ─────────────────────────────────────────────────────

def test_a_company_confirmation_holds_the_hash_of_the_content(sources, db):
    company = _confirmed(db, sources)
    assert re.fullmatch(r"[0-9a-f]{64}", company.apply_confirmed_hash)
    assert company.apply_confirmed_hash == sources.company_hash(company)
    assert company.apply_confirmed_at is not None
    assert sources.is_company_confirmed(company) is True


def test_a_company_that_changed_after_the_job_seeker_saw_it(sources, db):
    company = _company(db)
    seen = sources.company_hash(company)
    company.scrape_urls = ["https://other.example.test"]
    db.commit()
    with pytest.raises(sources.ContentChanged):
        sources.confirm_company(db, company.id, seen)
    assert (company.apply_confirmed_hash, company.apply_confirmed_at) == (None, None)


def test_the_next_confirmation_makes_a_changed_company_trusted_again(sources, db):
    company = _confirmed(db, sources)
    company.scrape_urls = ["https://other.example.test"]
    db.commit()
    sources.confirm_company(db, company.id, sources.company_hash(company))
    assert sources.is_company_confirmed(company) is True


# ── Master CV (AC-35) ────────────────────────────────────────────────────────

def test_no_master_cv_without_a_confirmation(sources, db):
    _resume(db)
    assert sources.master_cv(db) is None


def test_a_confirmed_cv_is_the_master_cv(sources, db):
    resume = _resume(db)
    assert _confirm_cv(db, sources, resume).id == resume.id
    assert resume.master_confirmed_hash == sources.cv_hash(resume)
    assert re.fullmatch(r"[0-9a-f]{64}", resume.master_confirmed_hash)
    assert resume.master_confirmed_at is not None
    assert sources.master_cv(db).id == resume.id


def test_the_cv_hash_does_not_depend_on_the_key_order(sources):
    one = Resume(json_data={"a": 1, "b": {"c": "ü", "d": [1, 2]}})
    two = Resume(json_data={"b": {"d": [1, 2], "c": "ü"}, "a": 1})
    three = Resume(json_data={"a": 1, "b": {"c": "ü", "d": [2, 1]}})
    assert sources.cv_hash(one) == sources.cv_hash(two) != sources.cv_hash(three)


def test_a_cv_change_cancels_the_confirmation(sources, db):
    resume = _resume(db)
    _confirm_cv(db, sources, resume)
    resume.json_data = {**resume.json_data, "summary": "Senior Developer"}
    db.commit()
    assert sources.master_cv(db) is None


def test_a_cv_that_changed_after_the_job_seeker_saw_it(sources, db):
    resume = _resume(db)
    seen = sources.cv_hash(resume)
    resume.json_data = {"summary": "Changed"}
    db.commit()
    with pytest.raises(sources.ContentChanged):
        sources.confirm_master_cv(db, resume.id, seen)
    assert resume.master_confirmed_hash is None


def test_a_new_master_cv_cancels_the_previous_one(sources, db):
    first = _resume(db)
    second = _resume(db, name="Second CV", json_data={"summary": "Lead"})
    _confirm_cv(db, sources, first)
    _confirm_cv(db, sources, second)
    assert sources.master_cv(db).id == second.id
    second.json_data = {"summary": "Changed"}
    db.commit()
    assert sources.master_cv(db) is None, "the first confirmation must not come back"


def test_a_tailored_cv_cannot_be_the_master_cv(sources, db):
    tailored = _resume(db, is_base=False)
    assert _confirm_cv(db, sources, tailored) is None
    assert sources.master_cv(db) is None


def test_the_master_cv_of_another_account_looks_absent(sources, db, member):
    with use_account(member, session=db):
        resume = _resume(db)
        _confirm_cv(db, sources, resume)
        resume_id, content_hash = resume.id, sources.cv_hash(resume)
    assert sources.master_cv(db) is None
    assert sources.confirm_master_cv(db, resume_id, content_hash) is None
    assert sources.confirm_master_cv(db, uuid.uuid4(), content_hash) is None


# ── Transaction and log ──────────────────────────────────────────────────────

def test_a_confirmation_does_not_commit(sources, db):
    resume, company = _resume(db), _company(db)
    sources.confirm_master_cv(db, resume.id, sources.cv_hash(resume))
    sources.confirm_company(db, company.id, sources.company_hash(company))
    db.rollback()
    assert (resume.master_confirmed_hash, company.apply_confirmed_hash) == (None, None)


def test_the_module_docstring_states_the_transaction_rule(sources):
    assert re.search(r"flush|commit", sources.__doc__ or "", re.IGNORECASE)


def test_the_log_holds_no_company_title_or_link(sources, db, caplog):
    caplog.set_level(logging.DEBUG, logger="jobnavigator")
    _confirmed(db, sources, name="Secretcompany GmbH")
    job = _career_job(db, company="Secretcompany GmbH", title="Secrettitle")
    _check(sources, db, job)
    with pytest.raises(sources.FormUrlNotAllowed):
        _form(sources, db, job, company="Secretcompany GmbH",
              form_url="https://www.indeed.com/viewjob?jk=secretlink")
    own = " ".join(r.getMessage() for r in caplog.records if r.name.startswith("jobnavigator"))
    assert not re.search("secret(company|title|link)", own, re.IGNORECASE)
