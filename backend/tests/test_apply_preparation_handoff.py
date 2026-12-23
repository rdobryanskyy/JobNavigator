"""T16: the consents (AC-24) and each Handoff of the preparation (AC-11, AC-39, Flow 3).

The contract is in apply_preparation_harness.py.
"""
import pytest

from backend.accounts import context as mt
from backend.tests.apply_preparation_harness import (
    CAREER_URL, GH_URL, PERSONIO_URL, by_id, confirm_systems, consent, models, Setup,
    structure,
)
from backend.tests.test_apply_worker_loop import FakeLock, Loop

pytestmark = pytest.mark.asyncio


@pytest.fixture
def setup(test_db, monkeypatch):
    return Setup(test_db, monkeypatch)


# ── Consents (AC-24) ─────────────────────────────────────────────────────────

_PROCESSING_EN = "I consent to the processing of my personal data for this application."
_PROCESSING_DE = "Ich stimme der Verarbeitung meiner Daten für diese Bewerbung zu."


async def _consents(setup, *items, status="ready"):
    package_id = await setup.ready(setup.job(url=PERSONIO_URL),
                                   form=structure(consents=list(items)))
    package = setup.package(package_id)
    assert {i["kind"] for i in package.open_items} <= {
        "answer_missing", "answer_to_confirm", "answer_expired", "fact_without_source",
        "document_missing"}
    assert setup.copies(package_id)[-1].consents == package.consents
    reason = None if status == "ready" else "consent_not_allowed"
    assert (package.status, package.reason_code) == (status, reason)
    assert bool(package.reason_detail) is (status != "ready")
    return {c["consent_id"]: c["accepted"] for c in package.consents}


@pytest.mark.parametrize("text", [
    _PROCESSING_EN, _PROCESSING_DE,
    "I agree to the processing of my personal data as part of the application process.",
    "Ich willige in die Verarbeitung meiner personenbezogenen Daten im Rahmen des "
    "Bewerbungsverfahrens ein.",
    "Ich bin mit der Verarbeitung meiner Daten zum Zwecke der Bewerbung einverstanden.",
    "Einwilligung in die Verarbeitung meiner personenbezogenen Daten für das Bewerbungsverfahren"])
async def test_a_mandatory_data_processing_consent_is_accepted(setup, text):
    assert await _consents(setup, consent("c1", text, True)) == {"c1": True}


@pytest.mark.parametrize("required", [False, None])
async def test_a_consent_that_is_not_mandatory_stays_empty(setup, required):
    accepted = await _consents(
        setup, consent("c1", _PROCESSING_EN, required),
        consent("c2", "I would like to join the talent pool.", required))

    assert accepted == {"c1": False, "c2": False}


@pytest.mark.parametrize("text", [
    "I agree to the transfer of my data to other companies of the group.",
    "I consent to the processing of my personal data for the talent pool.",
    "Ich möchte in den Talentpool aufgenommen werden.",
    "I accept the general terms and conditions.",
    "I agree to receive the marketing newsletter.",
    "I consent to the processing of my application data for similar positions.",
    "I consent to the processing of my personal data for this application and for 24 months "
    "after the end of the process.",
    "I consent to the processing of my application data by your talent community.",
    "I consent to automated processing and profiling of my application data by an AI partner.",
    "Ich willige in die Verarbeitung meiner Daten für diese Bewerbung ein, auch über diese "
    "Bewerbung hinaus.",
    "Ich willige in die Verarbeitung meiner Gesundheitsdaten für diese Bewerbung ein.",
    "I do not consent to the processing of my personal data for this application.",
    "Ich stimme der Verarbeitung meiner Daten für diese Bewerbung nicht zu."])
async def test_a_mandatory_consent_with_another_subject_is_left_to_the_job_seeker(setup, text):
    accepted = await _consents(setup, consent("c1", text, True), status="needs_input")

    assert accepted == {"c1": False}


# ── Handoff (AC-11, AC-39, Flow 3) ───────────────────────────────────────────

def _assert_handoff(setup, package_id, reason):
    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("handoff", reason)
    assert package.resume_id and package.cover_letter_id   # the documents are ready
    cvs, letters = setup.tailored(package.job_id)
    assert (cvs, letters) == ({package.resume_id}, {package.cover_letter_id})
    assert setup.db.query(models().Submission).count() == 0
    return package


async def test_a_vacancy_without_a_form_gets_documents_and_a_handoff(setup):
    package_id = await setup.request(setup.board_job())
    assert setup.package(package_id).form_read_status is None
    await setup.step(package_id)

    package = _assert_handoff(setup, package_id, "channel_unsupported")
    assert package.form_url is None


@pytest.mark.parametrize("reason", ["form_unreadable", "form_structure_unknown",
                                    "captcha_required", "login_required", "technical_failure",
                                    "channel_unsupported"])
async def test_a_form_that_the_worker_cannot_read_gives_a_handoff(setup, reason):
    package_id = await setup.request()
    setup.finish_read(package_id, reason=reason)
    await setup.step(package_id)

    package = _assert_handoff(setup, package_id, reason)
    assert package.form_url == GH_URL


async def test_a_system_without_confirmed_terms_gives_a_handoff(setup, monkeypatch):
    """The real worker and the real adapters, with the empty list of confirmed systems."""
    from backend.apply.adapters.base import CONFIRMED_SYSTEMS  # noqa: F401
    from backend.apply.worker import Worker

    confirm_systems(monkeypatch)
    package_id = await setup.request()
    if setup.package(package_id).form_read_status == "requested":
        loop = Loop(rounds=3)
        with mt.no_account_context():
            await Worker(FakeLock(), clock=loop.clock, sleep=loop.sleep).run(loop.stop)
    await setup.step(package_id)

    package = _assert_handoff(setup, package_id, "channel_unsupported")
    assert package.reason_detail
    assert setup.web.requests == []   # nobody read the form


async def test_a_form_of_a_system_without_confirmation_is_not_approvable(setup, monkeypatch):
    """The terms were confirmed for the read, and are not now (AC-39)."""
    package_id = await setup.request()
    setup.finish_read(package_id)
    confirm_systems(monkeypatch)

    await setup.step(package_id)

    package = _assert_handoff(setup, package_id, "channel_unsupported")
    assert package.reason_detail
    assert by_id(package.answers)["question_1001"]["value"] == "No"   # answers to copy


async def test_a_career_page_without_a_known_system_gives_a_handoff(setup):
    package_id = await setup.request(setup.job(url=CAREER_URL))
    if setup.package(package_id).form_read_status == "requested":
        setup.finish_read(package_id, reason="channel_unsupported")
    await setup.step(package_id)

    _assert_handoff(setup, package_id, "channel_unsupported")


async def test_a_closed_vacancy_gets_no_copy(setup):
    setup.vacancy.answer = ("closed", None)

    package_id = await setup.ready()

    package = setup.package(package_id)
    assert package.status in ("handoff", "closed")
    assert package.reason_code == "vacancy_closed"
    assert setup.copies(package_id) == []


async def test_an_unknown_state_of_the_vacancy_gets_no_copy(setup):
    setup.vacancy.answer = ("unknown", None)

    package_id = await setup.ready()

    assert setup.package(package_id).status in ("preparing", "handoff")
    assert setup.copies(package_id) == []
