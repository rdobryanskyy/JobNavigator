"""T24: turn on Unattended Mode, select new vacancies and queue them (AC-12, AC-25, AC-29).

The contract is in apply_unattended_harness.py. The conditions of AC-13 are in
test_apply_unattended_conditions.py, the limit, the accounts and the races in
test_apply_unattended_limits.py.
"""
import logging
import socket
from datetime import timedelta

import pytest

from backend.apply import repo_settings, sending
from backend.tests.apply_fixtures import make_package
from backend.tests.apply_preparation_harness import confirm_systems, models, preparation
from backend.tests.apply_unattended_harness import (
    Auto, trial_run, trial_submission, unattended,
)


@pytest.fixture
def auto(test_db, monkeypatch):
    return Auto(test_db, monkeypatch)


def _settings(db):
    db.expire_all()
    return repo_settings.get_settings(db)


def _refusal(db, **values):
    module = unattended()
    arguments = {"allowed_ats": ["greenhouse"], "min_score": 80, "daily_limit": 5, **values}
    with pytest.raises(module.EnableError) as caught:
        module.enable_unattended(db, **arguments)
    settings = _settings(db)
    assert settings is None or settings.unattended_enabled_at is None
    return caught.value


# ── Turn on (AC-12, AC-25) ───────────────────────────────────────────────────

def test_the_mode_is_refused_after_19_and_starts_after_20_confirmed(auto):
    trial_run(auto.db, 19)

    error = _refusal(auto.db)

    assert error.code == "apply.trial_run_incomplete"
    assert error.details == {"confirmed": 19, "required": 20, "remaining": 1}

    trial_submission(auto.db)
    unattended().enable_unattended(auto.db, allowed_ats=["greenhouse"])

    settings = _settings(auto.db)
    assert settings.unattended_enabled_at is not None
    assert (settings.min_score, settings.daily_limit, settings.allowed_ats) == (
        80, 5, ["greenhouse"])


@pytest.mark.parametrize("values", [
    {"mode": "unattended"}, {"status": "failed"}, {"status": "unconfirmed"},
    {"status": "handoff"}])
def test_other_submissions_do_not_count_for_the_trial_run(auto, values):
    trial_run(auto.db, 19)
    trial_submission(auto.db, **values)

    assert _refusal(auto.db).details["remaining"] == 1


def test_a_marked_error_starts_the_trial_run_again(auto):
    trial_run(auto.db, 20)
    sending.mark_error(auto.db, trial_submission(auto.db).id)

    error = _refusal(auto.db)

    assert (error.code, error.details["remaining"]) == ("apply.trial_run_incomplete", 20)


_SCORE = {"field": "min_score", "minimum": 70, "maximum": 100}
_LIMIT = {"field": "daily_limit", "minimum": 1, "maximum": 10}


@pytest.mark.parametrize("values, code, details", [
    ({"allowed_ats": []}, "apply.no_allowed_ats", {}),
    ({"allowed_ats": ["lever", "greenhouse"]}, "apply.ats_not_supported", {"ats": ["lever"]}),
    ({"min_score": 69}, "apply.out_of_range", _SCORE),
    ({"min_score": 101}, "apply.out_of_range", _SCORE),
    ({"daily_limit": 0}, "apply.out_of_range", _LIMIT),
    ({"daily_limit": 11}, "apply.out_of_range", _LIMIT)])
def test_a_wrong_value_is_refused_with_its_code(auto, values, code, details):
    trial_run(auto.db)

    error = _refusal(auto.db, **values)

    assert (error.code, error.details) == (code, details)


def test_without_a_confirmed_system_the_mode_cannot_start(auto, monkeypatch):
    trial_run(auto.db)
    confirm_systems(monkeypatch)   # the production list

    assert _refusal(auto.db).code == "apply.ats_not_supported"


def test_stopped_sending_refuses_the_mode(auto):
    trial_run(auto.db)
    sending.stop_sending(auto.db)

    assert _refusal(auto.db).code == "apply.sending_stopped"


def test_without_a_master_cv_the_mode_cannot_start(auto):
    trial_run(auto.db)
    auto.master.master_confirmed_hash = None
    auto.db.commit()

    assert _refusal(auto.db).code == "apply.master_cv_not_confirmed"


def test_new_limits_keep_the_time_of_the_first_enable(auto):
    auto.enable()
    first = _settings(auto.db).unattended_enabled_at

    unattended().enable_unattended(
        auto.db, allowed_ats=["greenhouse"], min_score=85, daily_limit=2)

    settings = _settings(auto.db)
    assert settings.unattended_enabled_at == first
    assert (settings.min_score, settings.daily_limit) == (85, 2)


# ── Selection (AC-29) ────────────────────────────────────────────────────────

async def test_a_new_vacancy_is_prepared_and_queued_without_an_approval(auto):
    auto.enable()
    job = auto.vacancy_of()

    await auto.run()

    package = auto.of_job(job)
    assert (package.origin, package.status, package.form_read_status) == (
        "unattended", "preparing", "requested")
    await auto.finish()
    await auto.run()

    [submission] = auto.queued()
    assert (submission.package_id, submission.approved_at) == (package.id, None)
    assert submission.snapshot_sha256 == auto.copies(package.id)[-1].sha256
    assert auto.package(package.id).status == "approved"
    await auto.run()
    assert len(auto.queued()) == 1 and len(auto.packages()) == 1


async def test_a_request_keeps_the_origin_of_the_caller(auto):
    by_hand, by_mode = auto.vacancy_of(), auto.vacancy_of()

    manual, _ = await preparation().request_preparation(auto.db, by_hand.id)
    automatic, _ = await preparation().request_preparation(
        auto.db, by_mode.id, origin="unattended")

    assert (manual.origin, automatic.origin) == ("manual", "unattended")


async def test_without_the_mode_nothing_is_selected(auto):
    trial_run(auto.db)
    auto.vacancy_of()

    await auto.run()

    assert auto.packages() == [] and auto.queued() == []


async def test_a_vacancy_found_before_the_enable_is_not_taken(auto):
    before = models().utcnow() - timedelta(minutes=5)
    old = auto.vacancy_of(score=99, discovered_at=before)
    auto.enable()
    new = auto.vacancy_of(score=81)

    await auto.run()

    assert auto.of_job(old) is None
    assert auto.of_job(new) is not None


async def test_the_score_counts_the_signal_penalty(auto):
    auto.enable(daily_limit=1)
    low = auto.vacancy_of(score=95, signal_penalty=20)     # 75
    middle = auto.vacancy_of(score=90, signal_penalty=9)   # 81
    best = auto.vacancy_of(score=85)                       # 85

    await auto.run()

    assert [p.job_id for p in auto.packages()] == [best.id]
    assert auto.of_job(low) is None and auto.of_job(middle) is None


@pytest.mark.parametrize("score, penalty, taken", [
    (80, 0, True), (90, 10, True), (90, 11, False), (79, 0, False), (None, 0, False)])
async def test_the_minimum_score_is_the_border(auto, score, penalty, taken):
    auto.enable()
    job = auto.vacancy_of(score=score, signal_penalty=penalty)

    await auto.run()

    assert (auto.of_job(job) is not None) is taken


async def test_a_higher_score_goes_first_up_to_the_daily_limit(auto):
    auto.enable(daily_limit=2)
    third, first, second = (auto.vacancy_of(score=s) for s in (82, 97, 90))

    await auto.run()

    assert {p.job_id for p in auto.packages()} == {first.id, second.id}
    await auto.finish()
    await auto.run()
    assert auto.queued_jobs() == {first.id, second.id}
    assert auto.of_job(third) is None


async def test_a_preparation_in_progress_counts_for_the_limit(auto):
    auto.enable(daily_limit=1)
    auto.vacancy_of(score=95)
    auto.vacancy_of(score=90)

    await auto.run()
    await auto.run()

    assert len(auto.packages()) == 1


@pytest.mark.parametrize("values", [
    {"status": "duplicate"}, {"status": "skip"}, {"status": "ignored"}, {"status": "applied"}])
async def test_a_vacancy_that_is_out_of_the_feed_is_not_taken(auto, values):
    auto.enable()
    job = auto.vacancy_of(**values)

    await auto.run()

    assert auto.of_job(job) is None


async def test_a_copy_of_a_posting_is_not_taken(auto):
    before = models().utcnow() - timedelta(days=1)
    original = auto.vacancy_of(discovered_at=before)
    auto.enable()
    copy = auto.vacancy_of(duplicate_of=original.id)

    await auto.run()

    assert auto.of_job(copy) is None


async def test_a_vacancy_with_an_application_is_not_taken(auto):
    auto.enable()
    job = auto.vacancy_of()
    auto.db.add(models().Application(job_id=job.id, status="applied",
                                     applied_at=models().utcnow()))
    auto.db.commit()

    await auto.run()

    assert auto.of_job(job) is None and auto.queued() == []


async def test_a_manual_package_is_not_sent_without_an_approval(auto):
    auto.enable()
    job = auto.vacancy_of()
    package_id = await auto.ready(job, form={"questions": [], "consents": []})

    await auto.run()

    assert auto.queued() == []
    assert auto.package(package_id).origin == "manual"


async def test_an_application_that_is_prepared_again_needs_an_approval(auto):
    """AC-37."""
    auto.enable()
    package_id = await auto.prepared()
    await preparation().prepare_again(auto.db, package_id)
    await auto.finish()

    await auto.run()

    assert auto.package(package_id).status == "ready"
    assert auto.queued() == []


async def test_a_board_vacancy_without_a_form_is_not_taken(auto):
    auto.enable()
    job = auto.vacancy_of(source="linkedin", url="https://www.linkedin.com/jobs/view/1",
                          confirmed=False)

    await auto.run()

    assert auto.of_job(job) is None


async def test_a_blocklisted_company_is_not_prepared(auto):
    auto.enable()
    repo_settings.add_blocklist_entry(auto.db, name="Acorn Works AG", kind="other")
    auto.db.commit()
    job = auto.vacancy_of(company="Acorn Works")

    await auto.run()

    assert auto.of_job(job) is None and auto.model.calls == []


async def test_without_a_master_cv_the_run_selects_nothing(auto):
    auto.enable()
    auto.vacancy_of()
    auto.master.master_confirmed_hash = None
    auto.db.commit()

    await auto.run()

    assert auto.packages() == []


async def test_a_form_site_that_fails_does_not_block_or_repeat_without_end(auto, monkeypatch):
    auto.enable(daily_limit=1)
    broken = auto.vacancy_of(score=99, url="https://broken.invalid/jobs/1", confirmed=False)
    good = auto.vacancy_of(score=85)
    lookups, resolve = [], socket.getaddrinfo

    def count(host, *args, **kwargs):
        if host == "broken.invalid":
            lookups.append(host)
        return resolve(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", count)
    for _ in range(10):
        await auto.run()
    seen = len(lookups)
    for _ in range(10):
        await auto.run()

    assert len(lookups) == seen, "the broken vacancy is tried again without an end"
    assert auto.of_job(good) is not None
    assert auto.of_job(broken) is None or auto.of_job(broken).status == "handoff"


async def test_a_vacancy_is_tried_again_after_an_outage(auto, monkeypatch):
    auto.enable()
    jobs = [auto.vacancy_of() for _ in range(3)]
    resolve, now = socket.getaddrinfo, models().utcnow()

    def down(*_args, **_kwargs):
        raise socket.gaierror("no network")

    monkeypatch.setattr(socket, "getaddrinfo", down)
    for hours in range(0, 12, 2):
        await auto.run(now=now + timedelta(hours=hours))
    assert auto.packages() == []

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    await auto.run(now=now + timedelta(hours=40))

    assert all(auto.of_job(job) for job in jobs)


async def test_an_application_that_left_the_queue_is_not_queued_again(auto):
    """The Job Seeker removed it (AC-15), so the mode must not send it."""
    package_id = await auto.prepared()
    await auto.run()
    sending.remove_from_queue(auto.db, auto.queued()[0].id)

    await auto.run()

    assert auto.queued() == []
    assert auto.package(package_id).status in ("ready", "needs_input")


async def test_a_new_start_of_the_mode_leaves_the_older_vacancies(auto):
    """AC-29: only the vacancies found after the start."""
    package_id = await auto.prepared()
    sending.disable_unattended(auto.db)
    unattended().enable_unattended(auto.db, allowed_ats=["greenhouse"])

    await auto.run()

    assert auto.queued() == [] and auto.package(package_id).status == "ready"


async def test_a_failed_preparation_is_not_selected_again(auto):
    auto.enable()
    job = auto.vacancy_of()
    await auto.run()
    package_id = auto.of_job(job).id
    auto.finish_read(package_id, reason="form_unreadable")
    await auto.waiting()
    calls = len(auto.model.calls)

    await auto.run()
    await auto.run()

    assert [p.id for p in auto.packages()] == [package_id]
    assert auto.package(package_id).status == "handoff"
    assert len(auto.model.calls) == calls and auto.queued() == []


async def test_the_log_has_no_company_and_no_title(auto, caplog):
    auto.enable()
    caplog.set_level(logging.DEBUG, logger="jobnavigator.apply")
    job = auto.vacancy_of(title="SecretTitle Developer", company="Acorn Works")
    await auto.prepared(job)

    await auto.run()

    assert auto.queued()
    assert "Acorn" not in caplog.text and "SecretTitle" not in caplog.text


async def test_a_package_of_another_origin_is_never_queued(auto):
    auto.enable()
    make_package(auto.db, auto.vacancy_of())

    await auto.run()

    assert auto.queued() == []
