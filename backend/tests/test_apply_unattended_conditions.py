"""T24: each condition of AC-13 and each exception of AC-14, after the preparation.

Also AC-16 and AC-17, AC-19, AC-36, and a change during the check. The contract is in
apply_unattended_harness.py.
"""
from datetime import timedelta

import pytest

from backend.apply import answers, repo_settings, sending
from backend.tests.apply_fixtures import make_package
from backend.tests.apply_preparation_harness import (
    SALARY, WHY, age_answer, consent, models, question,
)
from backend.tests.apply_unattended_harness import (
    PROCESSING, Auto, form, trial_submission,
)


@pytest.fixture
def auto(test_db, monkeypatch):
    return Auto(test_db, monkeypatch)   # `prepared` turns the mode on


def _block(auto, name):
    repo_settings.add_blocklist_entry(auto.db, name=name, kind="other")
    auto.db.commit()


async def test_optional_consents_stay_empty_and_the_application_goes_out(auto):
    consents = [consent("c_processing", PROCESSING, True),
                consent("c_pool", "Keep my data in your talent pool.", False)]
    package_id = await auto.prepared(structure=form(consents=consents))

    await auto.run()

    assert len(auto.queued()) == 1
    accepted = {c["consent_id"]: c["accepted"] for c in auto.copies(package_id)[-1].consents}
    assert accepted == {"c_processing": True, "c_pool": False}


async def test_a_model_draft_is_not_a_verified_answer(auto):
    package_id = await auto.prepared(structure=form(question("question_1003", WHY)))

    await auto.run()

    auto.left(package_id, "answer_not_verified")


@pytest.mark.parametrize("source", ["master_cv", "job_seeker", None])
async def test_an_answer_without_a_verified_answer_is_not_enough(auto, source):
    package_id = await auto.prepared()
    email = {"question_id": "email", "text": "Email", "required": True, "options": [],
             "kind": "other", "country": None, "value": "erika@example.test", "source": source,
             "verified_answer_id": None}
    auto.rewrite_copy(package_id, answers=[*auto.package(package_id).answers, email])

    await auto.run()

    auto.left(package_id, "answer_not_verified")


async def test_a_new_copy_with_the_same_content_goes_out(auto):
    """The control of `rewrite_copy`: the next tests fail only because of their change."""
    package_id = await auto.prepared()
    auto.rewrite_copy(package_id)

    await auto.run()

    assert len(auto.queued()) == 1


async def test_a_fact_without_a_source_stops_the_sending(auto):
    package_id = await auto.prepared()
    fact = {"fact_id": "f_new", "text": "Invented fact.", "document": "cv", "source": None,
            "source_ref": None}
    auto.rewrite_copy(package_id, facts=[*auto.package(package_id).facts, fact])

    await auto.run()

    auto.left(package_id, "answer_not_verified")


async def test_an_expired_answer_stops_the_sending(auto):
    answer = repo_settings.create_answer(auto.db, kind="salary", value="70000", phrasing=SALARY).id
    auto.db.commit()
    package_id = await auto.prepared(structure=form(question("q_salary", SALARY)))
    age_answer(auto.db, answer)

    await auto.run()

    auto.left(package_id, "answer_not_verified")


async def test_a_signal_penalty_after_the_preparation_stops_the_sending(auto):
    package_id = await auto.prepared()
    job = auto.db.get(models().Job, auto.package(package_id).job_id)
    job.signal_penalty = 40
    auto.db.commit()

    await auto.run()

    auto.left(package_id, "score_below_minimum")


async def test_a_changed_vacancy_is_not_sent(auto):
    package_id = await auto.prepared()
    auto.vacancy.answer = ("open", "Another invented vacancy text.")

    await auto.run()

    auto.left(package_id, "content_changed")


async def test_an_unknown_state_of_the_vacancy_is_not_sent(auto):
    package_id = await auto.prepared()
    auto.vacancy.answer = ("unknown", None)

    await auto.run()

    assert auto.queued() == [] and auto.package(package_id).status == "ready"


async def test_a_closed_vacancy_closes_the_application(auto):
    """AC-06, an exception of AC-14."""
    package_id = await auto.prepared()
    auto.link.state = "closed"
    auto.vacancy.answer = ("closed", None)

    await auto.run()

    auto.left(package_id, "vacancy_closed", status="closed")


async def test_a_blocklist_entry_after_the_preparation_blocks_and_is_named(auto):
    """AC-17, an exception of AC-14."""
    package_id = await auto.prepared(auto.vacancy_of(company="Acorn Works"))
    _block(auto, "Acorn Works AG")

    await auto.run()

    auto.left(package_id, "blocklist_match")
    assert "Acorn Works AG" in (auto.package(package_id).reason_detail or "")


@pytest.mark.parametrize("case, first", [
    ("question", "answer_not_verified"), ("consent", "consent_not_allowed")])
async def test_the_reason_of_an_application_with_gaps_is_the_current_one(auto, case, first):
    """AC-17, AC-14: the Blocklist goes first, and the earlier reason comes back after it."""
    terms = consent("c_terms", "I accept the terms of the company.", True)
    gaps = (form(question("q_office", "Which office do you prefer?")) if case == "question"
            else form(consents=[terms]))
    package_id = await auto.prepared(
        auto.vacancy_of(company="Acorn Works"), gaps, status="needs_input")
    await auto.run()
    auto.left(package_id, first, "needs_input")
    detail = auto.package(package_id).reason_detail

    entry = repo_settings.add_blocklist_entry(auto.db, name="Acorn Works AG", kind="other").id
    auto.db.commit()
    await auto.run()
    auto.left(package_id, "blocklist_match", "needs_input")
    assert "Acorn Works AG" in auto.package(package_id).reason_detail

    repo_settings.delete_blocklist_entry(auto.db, entry)
    auto.db.commit()
    await auto.run()
    auto.left(package_id, first, "needs_input")
    assert auto.package(package_id).reason_detail == detail


async def test_a_similar_blocklist_name_needs_a_confirmation(auto):
    entry = repo_settings.add_blocklist_entry(auto.db, name="Cobalt System", kind="other").id
    auto.db.commit()
    package_id = await auto.prepared(auto.vacancy_of(company="Cobalt Systems"))

    await auto.run()

    auto.left(package_id, "company_similar")
    repo_settings.confirm_different_company(auto.db, entry, "Cobalt Systems")
    auto.db.commit()
    await auto.run()
    assert len(auto.queued()) == 1


@pytest.mark.parametrize("company", ["Confidential", "Hays"])
async def test_an_unknown_employer_needs_an_approval(auto, company):
    """AC-19."""
    package_id = await auto.prepared(auto.vacancy_of(company=company))

    await auto.run()

    auto.left(package_id, "employer_unknown")


async def test_the_same_role_at_the_company_needs_an_approval(auto):
    make_package(auto.db, None, company="Acorn Works", company_key="acorn works",
                 status="submitted", submitted_at=models().utcnow() - timedelta(days=10))
    package_id = await auto.prepared(auto.vacancy_of(company="Acorn Works"))

    await auto.run()

    auto.left(package_id, "role_similar")


async def test_a_system_that_is_not_allowed_needs_an_approval(auto):
    job = auto.vacancy_of(url="https://acorn-test.jobs.personio.de/job/1")
    package_id = await auto.prepared(job)

    await auto.run()

    auto.left(package_id, "ats_not_allowed")


@pytest.mark.parametrize("extra, status", [
    (consent("c_other", "I accept the terms of the talent community.", True), "needs_input"),
    (consent("c_unclear", "Share my data with the group companies.", None), "ready")])
async def test_another_or_unclear_mandatory_consent_needs_an_approval(auto, extra, status):
    consents = [consent("c_processing", PROCESSING, True), extra]
    package_id = await auto.prepared(structure=form(consents=consents), status=status)

    await auto.run()

    auto.left(package_id, "consent_not_allowed", status=status)


@pytest.mark.parametrize("case", ["company_not_confirmed", "links_changed", "menu_text",
                                  "imported"])
async def test_a_source_that_is_not_trusted_needs_an_approval(auto, case):
    """AC-36."""
    values = {"company_not_confirmed": {"confirmed": False},
              "menu_text": {"description": "Home\nJobs\nAbout\nContact"},
              "imported": {"source": "manual"}}.get(case, {})
    job = auto.vacancy_of(company="Acorn Works", **values)
    if case == "company_not_confirmed":
        auto.db.add(models().Company(name="Acorn Works", scrape_urls=[job.url]))
        auto.db.commit()
    package_id = await auto.prepared(job)
    if case == "links_changed":
        row = auto.db.query(models().Company).filter_by(name="Acorn Works").one()
        row.scrape_urls = ["https://careers.example.test/other"]
        auto.db.commit()

    await auto.run()

    auto.left(package_id, "source_not_trusted")


async def test_a_missing_current_employer_stops_the_sending(auto):
    """AC-18. The contract has no reason code for this case."""
    package_id = await auto.prepared()
    repo_settings.get_settings(auto.db).no_current_employer_confirmed_at = None
    auto.db.commit()

    await auto.run()

    auto.left(package_id, None)
    assert "current employer" in auto.package(package_id).reason_detail

    repo_settings.set_no_current_employer(auto.db)
    auto.db.commit()
    await auto.run()
    assert len(auto.queued()) == 1


# ── A change during the check wins ───────────────────────────────────────────

@pytest.mark.parametrize("change", ["mode_off", "stop", "blocklist", "answer"])
async def test_a_change_during_the_check_wins(auto, change):
    package_id = await auto.prepared(auto.vacancy_of(company="Acorn Works"))
    done = []

    def act():
        if done:
            return
        done.append(change)
        with models().SessionLocal() as db:
            if change == "mode_off":
                sending.disable_unattended(db)
            elif change == "stop":
                sending.stop_sending(db)
            elif change == "blocklist":
                repo_settings.add_blocklist_entry(db, name="Acorn Works", kind="other")
                db.commit()
            else:
                answers.remove_answer(db, auto.visa)

    auto.link.on_call = act

    await auto.run()

    assert done, "the run did not ask the site"
    assert auto.queued() == []
    assert auto.package(package_id).status in ("ready", "needs_input")


# ── Three failures (AC-16) ───────────────────────────────────────────────────

async def test_three_failures_turn_the_mode_off_before_a_selection(auto):
    """The worker can die after the third result, thus the run checks the series too."""
    auto.enable()
    for status in ("failed", "unconfirmed", "failed"):
        trial_submission(auto.db, mode="unattended", status=status,
                         finished_at=models().utcnow() + timedelta(seconds=1))
    job = auto.vacancy_of()

    await auto.run()

    settings = repo_settings.get_settings(auto.db)
    assert (settings.unattended_enabled_at, settings.unattended_off_reason) == (
        None, "three_failures")
    assert auto.of_job(job) is None and auto.queued() == []
