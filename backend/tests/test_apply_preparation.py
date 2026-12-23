"""T16: the preparation of an Application, each branch of SAD Flow 3.

AC-01, AC-19, AC-37.
Consents and Handoff: test_apply_preparation_handoff.py.
The contract is in apply_preparation_harness.py.
Each test imports the module in a helper, so that it fails on its own.
"""
import logging
import uuid

import pytest

from backend.accounts import context as mt
from backend.apply import approval, documents, repo, repo_settings, snapshots, sources
from backend.apply.domain.text import normalize_text
from backend.tests.apply_fixtures import make_package
from backend.tests.apply_preparation_harness import (
    GH_URL, LICENCE, NEW_GH_URL, SALARY, VACANCY, VISA, WHY,
    age_answer, by_id, models, open_items, preparation, question,
    Setup, structure,
)
from backend.tests.test_apply_documents import CONTROL, INVENTED

pytestmark = pytest.mark.asyncio


@pytest.fixture
def setup(test_db, monkeypatch):
    return Setup(test_db, monkeypatch)


# ── The request ──────────────────────────────────────────────────────────────

async def test_a_request_saves_the_package_and_asks_the_worker_to_read_the_form(setup, monkeypatch):
    from backend.apply.adapters.greenhouse import GreenhouseAdapter

    async def backend_must_not_read(*_args):
        raise AssertionError("the backend read the form")

    monkeypatch.setattr(GreenhouseAdapter, "_read_form", backend_must_not_read)

    package_id = await setup.request()
    await setup.step(package_id)   # the worker did not finish the read

    package = setup.package(package_id)
    assert (package.status, package.origin) == ("preparing", "manual")
    assert (package.form_url, package.form_source, package.ats) == (GH_URL, "career_page",
                                                                    "greenhouse")
    assert (package.form_read_status, package.form_read_attempts) == ("requested", 0)
    assert package.form_requested_at is not None
    assert setup.model.calls == [] and setup.copies(package_id) == []


async def test_a_second_request_makes_no_second_package(setup):
    job = setup.job()
    first, created = await preparation().request_preparation(setup.db, job.id)
    requested_at = setup.package(first.id).form_requested_at
    second, created_again = await preparation().request_preparation(setup.db, job.id)

    assert (created, created_again, second.id) == (True, False, first.id)
    assert setup.package(first.id).form_requested_at == requested_at
    assert setup.db.query(models().ApplicationPackage).count() == 1


async def test_a_request_for_a_ready_package_changes_nothing(setup):
    job = setup.job()
    package_id = await setup.ready(job)
    sha256, calls = setup.copies(package_id)[-1].sha256, len(setup.model.calls)

    again, created = await preparation().request_preparation(setup.db, job.id)
    await setup.waiting()

    assert (again.id, created) == (package_id, False)
    assert setup.package(package_id).status == "ready"
    assert [c.sha256 for c in setup.copies(package_id)] == [sha256]
    assert len(setup.model.calls) == calls


@pytest.mark.parametrize("status", ["submitted", "unconfirmed", "closed", "withdrawn", "handoff"])
async def test_a_finished_package_does_not_start_again_by_itself(setup, status):
    job = setup.job()
    existing = make_package(setup.db, job, status=status).id

    package, created = await preparation().request_preparation(setup.db, job.id)
    await setup.waiting()

    assert (package.id, created) == (existing, False)
    stored = setup.package(existing)
    assert (stored.status, stored.form_read_status) == (status, None)
    assert setup.model.calls == []


async def test_without_a_confirmed_master_cv_there_is_no_package(setup):
    setup.master.master_confirmed_hash = None
    setup.db.commit()

    with pytest.raises(documents.NoMasterCV):
        await setup.request()

    assert setup.db.query(models().ApplicationPackage).count() == 0


async def test_a_master_cv_that_changed_after_the_request_stops_the_preparation(setup):
    package_id = await setup.request()
    setup.finish_read(package_id)
    setup.master.json_data = {**setup.master.json_data, "summary": "Changed."}
    setup.db.commit()

    await setup.step(package_id)

    assert setup.model.calls == [] and setup.copies(package_id) == []
    assert setup.package(package_id).status != "ready"


@pytest.mark.parametrize("url", ["https://www.linkedin.com/jobs/view/1",
                                 "https://de.indeed.com/viewjob?jk=1"])
async def test_a_pasted_job_board_link_is_refused(setup, url):
    with pytest.raises(sources.FormUrlNotAllowed):
        await setup.request(setup.board_job(), form_url=url, company="Example GmbH")

    assert setup.db.query(models().ApplicationPackage).count() == 0


async def test_a_pasted_link_gives_the_form_of_a_job_board_vacancy(setup):
    package_id = await setup.ready(setup.board_job(), form_url=GH_URL, company="Example GmbH")

    package = setup.package(package_id)
    assert (package.status, package.form_source, package.form_url) == ("ready", "pasted", GH_URL)
    assert package.company == "Example GmbH"


async def test_a_site_that_does_not_answer_is_not_a_vacancy_without_a_form(setup):
    with pytest.raises(sources.FormSiteUnavailable):
        await setup.request(setup.job(url="https://gone.invalid/jobs/1"))

    assert setup.db.query(models().ApplicationPackage).count() == 0
    assert setup.model.calls == []


# ── The form is read: the copy (AC-01) ───────────────────────────────────────

async def test_a_complete_preparation_saves_a_ready_copy(setup):
    package_id = await setup.ready()

    package = setup.package(package_id)
    assert (package.status, package.reason_code, package.open_items) == ("ready", None, [])
    assert package.resume_id and package.cover_letter_id
    answers = by_id(package.answers)
    assert set(answers) == {"resume", "cover_letter", "question_1001", "question_1003"}
    visa = answers["question_1001"]
    assert (visa["value"], visa["source"], visa["verified_answer_id"]) == (
        "No", "verified_answer", str(setup.visa))
    assert (answers["question_1003"]["value"], answers["question_1003"]["source"]) == (
        CONTROL, "model_draft")
    assert answers["resume"]["value"] is None
    assert package.facts and all(f["source"] and f["source_ref"] for f in package.facts)
    assert [c["text"] for c in package.consents] == ["Consent to process your personal data."]
    [copy] = setup.copies(package_id)
    assert snapshots.verify_snapshot(copy)
    assert (copy.answers, copy.consents, copy.facts, copy.form_url) == (
        package.answers, package.consents, package.facts, GH_URL)
    assert copy.cv_pdf and copy.cover_letter_pdf
    assert copy.job_text == normalize_text(VACANCY)
    assert normalize_text(VISA) in copy.form_text
    assert setup.vacancy.urls == [GH_URL]


async def test_the_copy_of_a_ready_package_can_get_an_approval(setup):
    package_id = await setup.ready()

    submission = await setup.approve(package_id, setup.copies(package_id)[-1].sha256)

    assert submission.status == "queued"


async def test_the_model_gets_no_question_with_an_answer_and_no_sensitive_question(setup):
    package_id = await setup.ready(form=structure(question("q_salary", SALARY)))

    prompts = " ".join(c["prompt"] for c in setup.model.calls)
    assert WHY in prompts
    assert VISA not in prompts and SALARY not in prompts
    package = setup.package(package_id)
    assert by_id(package.answers)["q_salary"]["value"] is None   # no guess (AC-07)
    assert ("answer_missing", "q_salary") in open_items(package)
    assert package.status == "needs_input"
    assert len(setup.copies(package_id)) == 1   # Flow 3: needs_input has a copy


async def test_a_mandatory_fact_question_without_an_answer_needs_the_job_seeker(setup):
    package_id = await setup.ready(form=structure(question("q_licence", LICENCE)))

    package = setup.package(package_id)
    assert package.status == "needs_input"
    assert ("answer_missing", "q_licence") in open_items(package)


async def test_an_optional_question_without_an_answer_is_no_open_item(setup):
    package_id = await setup.ready(
        form=structure(question("q_licence", LICENCE, required=False)))

    package = setup.package(package_id)
    assert (package.status, package.open_items) == ("ready", [])


async def test_a_fact_without_a_source_is_an_open_item(setup):
    setup.model.set_reply(body_paragraphs=[CONTROL, INVENTED])

    package_id = await setup.ready()

    package = setup.package(package_id)
    unsourced = [f for f in package.facts if f["source"] is None]
    assert [f["text"] for f in unsourced] == [INVENTED]
    assert ("fact_without_source", unsourced[0]["fact_id"]) in open_items(package)
    assert package.status == "needs_input"


async def test_an_expired_answer_asks_again(setup):
    old = repo_settings.create_answer(setup.db, kind="salary", value="70000", phrasing=SALARY).id
    setup.db.commit()
    age_answer(setup.db, old)

    package_id = await setup.ready(form=structure(question("q_salary", SALARY)))

    package = setup.package(package_id)
    assert ("answer_expired", "q_salary") in open_items(package)
    assert by_id(package.answers)["q_salary"]["value"] is None


@pytest.mark.parametrize("company", ["Hays", "Confidential"])
async def test_an_unknown_employer_stays_empty_in_the_package(setup, company):
    package_id = await setup.ready(setup.job(company=company))

    package = setup.package(package_id)
    assert (package.company, package.company_key or None) == (None, None)
    assert package.status == "ready"   # it can go out after an Approval (AC-19)


# ── Preparation again (AC-37) ────────────────────────────────────────────────

async def test_the_old_copy_gets_no_approval_after_a_new_preparation(setup):
    package_id = await setup.ready()
    old = setup.copies(package_id)[-1].sha256

    await preparation().prepare_again(setup.db, package_id, form_url=NEW_GH_URL,
                                      company="Example GmbH")
    package = setup.package(package_id)
    assert (package.status, package.form_url, package.form_source) == (
        "preparing", NEW_GH_URL, "pasted")
    assert (package.form_read_status, package.form_read_attempts) == ("requested", 0)
    with pytest.raises(approval.ApprovalError):
        await setup.approve(package_id, old)

    setup.finish_read(package_id)
    await setup.step(package_id)

    new = setup.copies(package_id)[-1]
    assert new.sha256 != old and new.form_url == NEW_GH_URL
    with pytest.raises(approval.ApprovalError) as refused:
        await setup.approve(package_id, old)
    assert refused.value.code == "apply.snapshot_outdated"
    assert (await setup.approve(package_id, new.sha256)).status == "queued"


async def test_a_handoff_gets_a_form_link_later(setup):
    package_id = await setup.request(setup.board_job())
    await setup.step(package_id)

    await preparation().prepare_again(setup.db, package_id, form_url=GH_URL,
                                      company="Example GmbH")
    setup.finish_read(package_id)
    await setup.step(package_id)

    package = setup.package(package_id)
    assert (package.status, package.reason_code, package.form_source) == ("ready", None, "pasted")
    assert len(setup.copies(package_id)) == 1


async def test_a_withdrawn_package_can_be_prepared_again(setup):
    package_id = await setup.ready()
    repo.set_package_status(setup.db, package_id, "withdrawn")

    await preparation().prepare_again(setup.db, package_id)
    setup.finish_read(package_id)
    await setup.step(package_id)

    assert setup.package(package_id).status == "ready"


@pytest.mark.parametrize("status", ["preparing", "approved", "submitted", "unconfirmed",
                                    "closed"])
async def test_prepare_again_is_refused_in_other_states(setup, status):
    existing = make_package(setup.db, setup.job(), status=status).id

    with pytest.raises(repo.InvalidState):
        await preparation().prepare_again(setup.db, existing)

    assert setup.package(existing).status == status


async def test_prepare_again_with_a_job_board_link_changes_nothing(setup):
    package_id = await setup.ready()

    with pytest.raises(sources.FormUrlNotAllowed):
        await preparation().prepare_again(
            setup.db, package_id, form_url="https://www.linkedin.com/jobs/view/1", company="X")

    package = setup.package(package_id)
    assert (package.status, package.form_url) == ("ready", GH_URL)


async def test_old_generated_documents_do_not_collect(setup):
    job = setup.job()
    by_hand = models().Resume(name="by hand", is_base=False, parent_id=setup.master.id,
                              job_id=job.id, json_data={})
    setup.db.add(by_hand)
    setup.db.commit()
    by_hand_id = by_hand.id
    package_id = await setup.ready(job)

    for _ in range(2):
        await preparation().prepare_again(setup.db, package_id)
        setup.finish_read(package_id)
        await setup.step(package_id)

    package = setup.package(package_id)
    assert setup.tailored(job.id) == ({by_hand_id, package.resume_id}, {package.cover_letter_id})


# ── Account and logs ─────────────────────────────────────────────────────────

async def test_another_account_cannot_reach_the_preparation(setup):
    job = setup.job()
    package_id = await setup.ready(job)
    m = models()
    other = m.Account(name="Other", role="member", color=m.ACCOUNT_COLORS[1])
    setup.db.add(other)
    setup.db.commit()
    module = preparation()

    with mt.use_account(other.id), m.SessionLocal() as db:
        with pytest.raises(repo.NotFound):
            await module.request_preparation(db, job.id)
        with pytest.raises(repo.NotFound):
            await module.prepare_again(db, package_id)
        with pytest.raises(repo.NotFound):
            await module.continue_preparation(db, package_id, read_vacancy=setup.vacancy,
                                              render=setup.render)
        with pytest.raises(repo.NotFound):
            await module.request_preparation(db, uuid.uuid4())

    assert setup.package(package_id).status == "ready"


async def test_the_logs_have_no_private_text(setup, caplog):
    caplog.set_level(logging.DEBUG, logger="jobnavigator")

    await setup.ready()
    await setup.step(await setup.request(setup.board_job()))

    lines = " ".join(r.getMessage() for r in caplog.records
                     if r.name.startswith("jobnavigator.apply"))
    assert lines
    for private in ("Example GmbH", "Backend Developer", VISA, WHY, CONTROL, "Erika Muster",
                    VACANCY):
        assert private not in lines
