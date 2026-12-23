"""T27: a fact edit changes one place, and all facts come again from the full text (AC-02).

Also the no-change edit, the render error and the empty letter. The other tests of
`updateApplicationDraft` are in test_apply_routes_applications_draft.py.
"""
import asyncio
import copy
import json

import pytest

from backend.apply import snapshots, sources
from backend.tests.apply_preparation_harness import by_id, question
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    APPS, browser, client, error, ok, owner, person, setup, started,
)
from backend.tests.test_apply_documents import CONTROL, CV, INVENTED, SUMMARY
from backend.tests.test_apply_routes_applications_draft import (
    POOL, TYPED, _documents_text, _fact, _patch, _ready, _state,
)

LED = "Led a team of 3 developers."          # of Acme, the first entry
KUBERNETES = "Automated deployments with Kubernetes."   # of Beta, the second entry
PEOPLE = "I managed 900 people."


def _experience(acme=None, beta=None):
    entries = copy.deepcopy(CV["experience"])
    for entry, bullets in zip(entries, (acme, beta)):
        if bullets is not None:
            entry["bullets"] = bullets
    return entries


def _bullets(setup, package_id):
    data = json.loads(_documents_text(setup, package_id)[0])
    return [entry["bullets"] for entry in data["experience"]]


def _paragraphs(setup, package_id):
    return json.loads(_documents_text(setup, package_id)[1])["body_paragraphs"]


def _unsourced(setup, package_id):
    return [f for f in setup.package(package_id).facts if f["source"] is None]


def _edit(c, package_id, *edits):
    return _patch(c, package_id, fact_edits=[
        {"fact_id": fact["fact_id"], "new_text": text} for fact, text in edits])


def _confirm_master(setup, data):
    setup.master.json_data = data
    setup.db.commit()
    sources.confirm_master_cv(setup.db, setup.master.id, sources.cv_hash(setup.master))
    setup.db.commit()


# ── The place of the fact ────────────────────────────────────────────────────

def test_the_same_text_gives_no_source_below_another_employer(browser, setup, started):
    package_id = _ready(setup, experience=_experience(beta=[LED]))
    fact, = _unsourced(setup, package_id)

    body = ok(_edit(browser, package_id, (fact, LED)))

    assert body["status"] == "needs_input"
    assert [f["text"] for f in _unsourced(setup, package_id)] == [LED]


def test_two_equal_facts_are_checked_each_in_its_entry(browser, setup, started):
    package_id = _ready(setup, experience=_experience(acme=[PEOPLE], beta=[INVENTED]))
    first, second = _unsourced(setup, package_id)

    body = ok(_edit(browser, package_id, (first, LED), (second, LED)))

    assert _bullets(setup, package_id) == [[LED], [LED]]
    facts = [f for f in setup.package(package_id).facts if f["text"] == LED]
    assert [f["source"] for f in facts] == ["master_cv", None]
    assert len({f["fact_id"] for f in setup.package(package_id).facts}) == len(
        setup.package(package_id).facts)
    assert body["status"] == "needs_input"


def test_the_entry_is_found_by_its_employer(browser, setup, started):
    """A new Master CV can have a new first employer."""
    hired = "Hired 12 engineers."
    package_id = _ready(setup, experience=_experience(acme=[PEOPLE], beta=[KUBERNETES]))
    data = copy.deepcopy(CV)
    data["experience"].insert(0, {"company": "NewCo AG", "title": "CTO",
                                  "date": "2026 - present", "bullets": [hired]})
    _confirm_master(setup, data)

    ok(_edit(browser, package_id, (_unsourced(setup, package_id)[0], hired)))

    assert [f["text"] for f in _unsourced(setup, package_id)] == [hired]
    kept = _fact(setup, package_id, KUBERNETES, "cv")
    assert (kept["source"], kept["source_ref"].split(".")[0]) == ("master_cv", "experience[2]")


def test_the_removal_of_a_false_bullet_keeps_the_true_one(browser, setup, started):
    package_id = _ready(setup, experience=_experience(beta=[KUBERNETES, LED]))
    fact, = _unsourced(setup, package_id)

    body = ok(_edit(browser, package_id, (fact, None)))

    acme, beta = _bullets(setup, package_id)
    assert LED in acme and beta == [KUBERNETES]
    assert body["status"] == "ready"


def test_edits_of_one_request_do_not_change_each_other(browser, setup, started):
    cats, dogs = "I like cats.", "I like dogs."
    package_id = _ready(setup, body_paragraphs=[f"{cats} {dogs}"])

    ok(_edit(browser, package_id, (_fact(setup, package_id, cats, "cover_letter"), dogs),
             (_fact(setup, package_id, dogs, "cover_letter"), cats)))

    assert _paragraphs(setup, package_id) == [f"{dogs} {cats}"]


# ── The facts agree with the document ────────────────────────────────────────

@pytest.mark.parametrize("new", ["I managed a budget of 9 million euros", LED[:-1]])
def test_a_text_without_its_period_does_not_join_the_next_sentence(browser, setup, started, new):
    package_id = _ready(setup, body_paragraphs=[f"{INVENTED} {CONTROL}"])
    fact, = _unsourced(setup, package_id)

    ok(_edit(browser, package_id, (fact, new)))

    assert _paragraphs(setup, package_id) == [f"{new}. {CONTROL}"]
    changed = _fact(setup, package_id, f"{new}.", "cover_letter")
    ok(_edit(browser, package_id, (changed, None)))
    assert _paragraphs(setup, package_id) == [CONTROL]
    assert _unsourced(setup, package_id) == []


def test_a_part_of_a_longer_source_stays(browser, setup, started):
    part = "It never went live."
    full = f"Built the Orion prototype. {part}"
    data = copy.deepcopy(CV)
    data["experience"][0]["bullets"] = [full]
    _confirm_master(setup, data)
    package_id = _ready(setup, experience=copy.deepcopy(data["experience"]),
                        body_paragraphs=[full, part])

    ok(_edit(browser, package_id, (_unsourced(setup, package_id)[0], None)))

    assert _paragraphs(setup, package_id) == [full]


def test_a_skill_can_be_replaced_and_removed(browser, setup, started):
    package_id = _ready(setup, skills={"Languages": ["Python", "Cobol"]})
    fact, = _unsourced(setup, package_id)

    ok(_edit(browser, package_id, (fact, "Fortran, Rust")))
    assert [f["text"] for f in _unsourced(setup, package_id)] == ["Fortran", "Rust"]

    body = ok(_edit(browser, package_id, *((f, None) for f in _unsourced(setup, package_id))))
    assert body["status"] == "ready"
    skills = json.loads(_documents_text(setup, package_id)[0])["skills"]
    assert skills == {"Languages": ["Python"]}


def test_an_edit_checks_all_sources_again(browser, setup, started):
    package_id = _ready(setup, consents=[POOL])
    data = copy.deepcopy(CV)
    data["experience"][0]["bullets"] = ["Wrote tests."]
    _confirm_master(setup, data)

    body = ok(_patch(browser, package_id, consents=[{"consent_id": "c_pool", "accepted": True}]))

    assert body["status"] == "needs_input"
    assert CONTROL in [f["text"] for f in _unsourced(setup, package_id)]


def test_a_false_sentence_stays_a_fact_in_a_typed_answer(browser, setup, started):
    package_id = _ready(setup, answers=[
        {"question_id": "question_1003", "answer": INVENTED, "source_ref": None}])

    body = ok(_patch(browser, package_id, open_answers=[
        {"question_id": "question_1003", "value": f"{INVENTED} {TYPED}"}]))

    assert body["status"] == "needs_input"
    assert [f["text"] for f in _unsourced(setup, package_id)] == [INVENTED]


# ── No change, an empty letter and a render error ────────────────────────────

def test_an_edit_without_a_change_keeps_the_reason_and_the_copy(browser, setup, started):
    package_id = _ready(setup, consents=[POOL])
    package = setup.package(package_id)
    package.reason_code, package.reason_detail = "blocklist_match", "Example"
    setup.db.commit()
    before = _state(setup, package_id)

    ok(_patch(browser, package_id, consents=[]))
    assert _state(setup, package_id) == before
    assert setup.package(package_id).reason_code == "blocklist_match"

    ok(_patch(browser, package_id, consents=[{"consent_id": "c_pool", "accepted": True}]))
    package = setup.package(package_id)
    assert (package.reason_code, package.reason_detail) == ("blocklist_match", "Example")


def test_the_letter_cannot_become_empty(browser, setup, started):
    package_id = _ready(setup, body_paragraphs=[INVENTED])
    before = _state(setup, package_id)

    r = _edit(browser, package_id, (_unsourced(setup, package_id)[0], None))

    error(r, 422, "apply.invalid_value", {"field": "fact_edits"})
    assert _state(setup, package_id) == before
    assert _paragraphs(setup, package_id) == [INVENTED]


def test_a_render_error_saves_nothing_and_the_same_request_can_succeed(
        browser, setup, started, monkeypatch):
    package_id = _ready(setup, body_paragraphs=[CONTROL, INVENTED])
    fact, = _unsourced(setup, package_id)
    before = (_state(setup, package_id), _documents_text(setup, package_id))

    async def fail(*_args, **_kwargs):
        raise RuntimeError("no browser")

    with monkeypatch.context() as patch:
        patch.setattr(snapshots, "_render_offline", fail)
        error(_edit(browser, package_id, (fact, None)), 503, "apply.copy_failed")
    assert (_state(setup, package_id), _documents_text(setup, package_id)) == before

    assert ok(_edit(browser, package_id, (fact, None)))["status"] == "ready"
    copy_now = setup.copies(package_id)[-1]
    assert asyncio.run(setup.approve(package_id, copy_now.sha256)).status == "queued"


def test_a_change_during_the_render_wins(browser, setup, started, monkeypatch):
    package_id = _ready(setup, body_paragraphs=[CONTROL, INVENTED], consents=[POOL])
    fact, = _unsourced(setup, package_id)
    render, done = snapshots._render_offline, []

    async def change(*args, **kwargs):
        if not done:
            done.append(True)
            package = setup.package(package_id)
            package.consents = [{**POOL, "accepted": True}]
            setup.db.commit()
        return await render(*args, **kwargs)

    monkeypatch.setattr(snapshots, "_render_offline", change)
    error(_edit(browser, package_id, (fact, None)), 409, "apply.invalid_state")

    assert setup.package(package_id).consents == [{**POOL, "accepted": True}]
    assert INVENTED in _documents_text(setup, package_id)[1]


def test_the_summary_is_a_place_of_its_own(browser, setup, started):
    package_id = _ready(setup, summary=f"{SUMMARY} {PEOPLE}",
                        experience=_experience(beta=[PEOPLE]))
    in_summary, in_beta = _unsourced(setup, package_id)

    ok(_edit(browser, package_id, (in_beta, None)))

    assert PEOPLE in json.loads(_documents_text(setup, package_id)[0])["summary"]
    assert [f["text"] for f in _unsourced(setup, package_id)] == [PEOPLE]


# ── Answers ──────────────────────────────────────────────────────────────────

def _drafted(setup, text, *extra, more=()):
    return _ready(setup, *extra, answers=[
        {"question_id": "question_1003", "answer": text, "source_ref": None}, *more])


@pytest.mark.parametrize("end", ["", "."])
def test_each_sentence_of_a_new_fact_in_an_answer_is_checked(browser, setup, started, end):
    package_id = _drafted(setup, f"{INVENTED} {LED}")
    fact, = _unsourced(setup, package_id)

    body = ok(_edit(browser, package_id, (fact, f"{LED} {PEOPLE[:-1]}{end}")))

    assert body["status"] == "needs_input"
    assert [f["text"] for f in _unsourced(setup, package_id)] == [PEOPLE]


def test_a_typed_answer_gets_no_fact_of_another_answer(browser, setup, started):
    place = question("q_place", "Where do you prefer to sit?", options=("Mainz", "Berlin"))
    office = question("q_office", "Which office do you prefer?")
    package_id = _drafted(setup, CONTROL, place, office,
                          more=[{"question_id": "q_place", "answer": "Mainz"}])
    river = "I like the river in Mainz."

    ok(_patch(browser, package_id, open_answers=[{"question_id": "q_office", "value": river}]))

    assert river not in [f["text"] for f in setup.package(package_id).facts]


def test_an_edit_keeps_the_line_breaks_of_the_other_text(browser, setup, started):
    package_id = _drafted(setup, f"{INVENTED}\n\n{LED}\n{CONTROL}")
    fact, = _unsourced(setup, package_id)

    ok(_edit(browser, package_id, (fact, SUMMARY)))
    answers = by_id(setup.package(package_id).answers)
    assert answers["question_1003"]["value"] == f"{SUMMARY}\n\n{LED}\n{CONTROL}"


# ── Rare documents ───────────────────────────────────────────────────────────

def test_a_repeated_sentence_does_not_move_the_place(browser, setup, started):
    cats = "I like cats."
    package_id = _ready(setup, body_paragraphs=[
        f"{cats} I like dogs. {cats}", f"{cats} I like birds."])
    second = [f for f in _unsourced(setup, package_id) if f["text"] == cats][1]

    ok(_edit(browser, package_id, (second, CONTROL)))

    assert _paragraphs(setup, package_id) == [
        f"{cats} I like dogs. {cats}", f"{CONTROL} I like birds."]


def test_two_entries_of_one_employer_keep_their_own_sources(browser, setup, started):
    data = copy.deepcopy(CV)
    for entry, dates in zip(data["experience"], ("2021 - 2023", "2018 - 2020")):
        entry.pop("date")
        entry.update(company="Acme GmbH", title="Developer", dates=dates)
    _confirm_master(setup, data)
    package_id = _ready(setup, experience=copy.deepcopy(data["experience"]), consents=[POOL])

    body = ok(_patch(browser, package_id, consents=[{"consent_id": "c_pool", "accepted": True}]))

    assert body["status"] == "ready" and _unsourced(setup, package_id) == []


def test_the_same_edit_checks_again_after_a_new_confirmation(browser, setup, started):
    package_id = _ready(setup, consents=[POOL])
    choice = [{"consent_id": "c_pool", "accepted": True}]
    confirmed = setup.master.master_confirmed_hash
    setup.master.master_confirmed_hash = None
    setup.db.commit()
    assert ok(_patch(browser, package_id, consents=choice))["status"] == "needs_input"

    setup.master.master_confirmed_hash = confirmed
    setup.db.commit()

    assert ok(_patch(browser, package_id, consents=choice))["status"] == "ready"
    assert _unsourced(setup, package_id) == []
