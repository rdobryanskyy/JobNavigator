"""Harness of the T24 tests: an account with a Trial Run, confirmed career pages and vacancies.

Contract of backend.apply.unattended that the T24 tests fix:
  enable_unattended(db, *, allowed_ats, min_score=80, daily_limit=5, now=None) -> ApplySettings
      EnableError(code, details), nothing is saved: apply.trial_run_incomplete,
      apply.sending_stopped, apply.no_allowed_ats, apply.ats_not_supported,
      apply.out_of_range, apply.master_cv_not_confirmed (codes of openapi.yaml).
  async run_unattended(*, read_vacancy=None, render=None, check_link=None, now=None)
      The one call of the scheduler (T26) for all accounts. It selects new vacancies, requests
      their preparation with origin `unattended`, and queues each ready Application of that
      origin that meets AC-13. Else it saves the reason code on the package.
      `read_vacancy` and `render`: as preparation. `check_link`: as approval.check_package.
The worker reads the form and `preparation.continue_waiting` finishes the preparation.
"""
import asyncio
import importlib
import itertools
from datetime import timedelta

from backend.accounts import context as mt
from backend.apply import repo_settings, sources
from backend.tests.apply_fixtures import make_job, make_package, make_submission
from backend.tests.apply_preparation_harness import (
    VISA, Setup, confirm_systems, consent, models, question,
)

DESCRIPTION = (
    "Your tasks: you build and run the invented interfaces of our product with care. "
    "You work with a small team and you decide together how the services grow.\n"
    "Your profile: you have experience with Python and you like to write tests. "
    "You can explain your decisions to the other people in the team.\n"
    "We offer flexible hours, thirty days of vacation and a budget for your training.")
PROCESSING = "I consent to the processing of my personal data for this application."
NAMES = ("Acorn Works", "Birch Labs", "Cobalt Systems", "Dune Analytics", "Ember Robotics")


def unattended():
    return importlib.import_module("backend.apply.unattended")


def form(*extra, consents=None):
    """A form that meets AC-13: documents, one verified answer and the processing consent."""
    if consents is None:
        consents = [consent("c_processing", PROCESSING, True)]
    return {"questions": [question("resume", "Resume/CV"),
                          question("cover_letter", "Cover Letter", required=False),
                          question("question_1001", VISA, options=("Yes", "No")), *extra],
            "consents": consents}


def trial_submission(db, *, mode="approval", status="confirmed", minutes_ago=60, **kw):
    """One earlier Submission that no vacancy of a test is similar to."""
    moment = models().utcnow() - timedelta(minutes=minutes_ago)
    package = make_package(db, make_job(db, company="Old Employer", title="Gardener"),
                           company="Old Employer", company_key="old employer", title="Gardener",
                           status="submitted" if status == "confirmed" else "handoff")
    defaults = dict(mode=mode, status=status, attempt=1, started_at=moment, finished_at=moment,
                    approved_at=moment if mode == "approval" else None)
    return make_submission(db, package, None, **{**defaults, **kw})


def trial_run(db, confirmed=20):
    for _ in range(confirmed):
        trial_submission(db)


class Link:
    """`check_link` of one test. `on_call` runs during the request to the site."""

    def __init__(self):
        self.state, self.on_call = "open", None

    async def __call__(self, url, fetch=None):
        if self.on_call:
            self.on_call()
        return self.state, "test"


class Auto(Setup):
    """Setup of T16 with the current employer answered and a fake `check_link`."""

    def __init__(self, db, monkeypatch):
        super().__init__(db, monkeypatch)
        self.link = Link()
        self._numbers = itertools.count()
        confirm_systems(monkeypatch, "greenhouse", "personio")
        repo_settings.set_no_current_employer(db)
        db.commit()

    def enable(self, **values):
        trial_run(self.db)
        defaults = {"allowed_ats": ["greenhouse"], "min_score": 80, "daily_limit": 5}
        unattended().enable_unattended(self.db, **{**defaults, **values})

    def company(self, name, url):
        """A career page that the Job Seeker confirmed (AC-36)."""
        row = models().Company(name=name, scrape_urls=[url])
        self.db.add(row)
        self.db.commit()
        sources.confirm_company(self.db, row.id, sources.company_hash(row))
        self.db.commit()
        return row

    def vacancy_of(self, *, score=90, confirmed=True, **values):
        """A new vacancy on its own career page. Each call has another company."""
        number = next(self._numbers)
        name = values.pop("company", NAMES[number % len(NAMES)])
        slug = f"invented{number}"
        url = values.pop("url", f"https://boards.greenhouse.io/{slug}/jobs/{1000 + number}")
        if confirmed and not self.db.query(models().Company).filter_by(name=name).first():
            self.company(name, url)
        defaults = dict(source="direct", url=url, company=name, title="Backend Developer",
                        description=DESCRIPTION, best_cv_score=score)
        return make_job(self.db, **{**defaults, **values})

    async def run(self, **kw):
        values = {"read_vacancy": self.vacancy, "render": self.render, "check_link": self.link,
                  **kw}
        with mt.no_account_context():
            await asyncio.wait_for(unattended().run_unattended(**values), 30)
        self.db.expire_all()

    def of_job(self, job):
        self.db.expire_all()
        package = models().ApplicationPackage
        return self.db.query(package).filter(package.job_id == job.id).first()

    def packages(self, origin="unattended"):
        self.db.expire_all()
        package = models().ApplicationPackage
        return self.db.query(package).filter(package.origin == origin).all()

    def queued(self):
        """The Unattended Submissions in the queue."""
        self.db.expire_all()
        submission = models().Submission
        return self.db.query(submission).filter(
            submission.mode == "unattended", submission.status == "queued").all()

    def queued_jobs(self):
        return {self.package(row.package_id).job_id for row in self.queued()}

    async def finish(self, form_of_all=None):
        """The worker reads each requested form, then the backend finishes the preparations."""
        package = models().ApplicationPackage
        self.db.expire_all()
        ids = [row.id for row in self.db.query(package.id).filter(
            package.form_read_status == "requested")]
        for package_id in ids:
            self.finish_read(package_id, form_of_all or form())
        await self.waiting()

    async def prepared(self, job=None, structure=None, status="ready"):
        """The id of an unattended package after its preparation, before the check of AC-13."""
        settings = repo_settings.get_settings(self.db)
        if settings is None or settings.unattended_enabled_at is None:
            job_time = job and job.discovered_at
            self.enable()
            if job_time:   # the test made the vacancy first: it is found after the enable
                job.discovered_at = models().utcnow()
                self.db.commit()
        job = job or self.vacancy_of()
        await self.run()
        await self.finish(structure or form())
        package = self.of_job(job)
        assert package is not None, "the run requested no preparation"
        assert (package.status, package.origin) == (status, "unattended"), package.reason_code
        return package.id

    def left(self, package_id, reason, status="ready"):
        """AC-14: not sent, and the package names the condition."""
        package = self.package(package_id)
        assert self.queued() == []
        assert (package.status, package.reason_code) == (status, reason)

    def rewrite_copy(self, package_id, **changes):
        """A new copy with other content, the same content in the draft."""
        old = self.copies(package_id)[-1]
        names = ("cv_pdf", "cover_letter_pdf", "answers", "consents", "facts", "job_text",
                 "form_text", "form_url")
        content = {name: changes.get(name, getattr(old, name)) for name in names}
        from backend.tests.apply_fixtures import make_snapshot
        package = self.package(package_id)
        for name in ("answers", "consents", "facts"):
            setattr(package, name, content[name])
        make_snapshot(self.db, package, version=old.version + 1, **content)
