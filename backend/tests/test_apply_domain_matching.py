"""T4: text, company and role comparison for Application (AC-05, AC-17, AC-23).

The modules are imported in fixtures, so that each test fails on its own."""
import hashlib
import importlib
import time
import unicodedata

import pytest


class _Lazy:
    """Import the module at first use, so that a test fails (not errors) without it."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, attr):
        return getattr(importlib.import_module(self._name), attr)


text = _Lazy("backend.apply.domain.text")
companies = _Lazy("backend.apply.domain.companies")
roles = _Lazy("backend.apply.domain.roles")


# ── AC-05: what counts as a change of the text ───────────────────────────────

BODY = "We are looking for a Technical Lead in München. You have 5 years of Python and SQL."

NOT_COUNTED = [
    ("layout_tags", BODY, ("<div><h2>We are looking for a Technical Lead in München.</h2>"
                           "<p>You have 5 years of <b>Python</b> and SQL.</p></div>")),
    ("layout_blocks_do_not_join_words", "Python SQL", "<ul><li>Python</li><li>SQL</li></ul>"),
    ("html_entities", BODY, BODY.replace(" ", "&nbsp;").replace("ü", "&uuml;")),
    ("spaces_and_line_breaks", BODY, "  " + BODY.replace(" ", " \n\t ") + "\n\n"),
    ("letter_case", BODY, BODY.upper()),
    ("punctuation", "Python, SQL; Docker.", "Python SQL Docker"),
    ("question_punctuation", "Haben Sie eine Arbeitserlaubnis?", "haben sie eine Arbeitserlaubnis"),
    ("unicode_form_of_umlaut", BODY, unicodedata.normalize("NFD", BODY)),
    ("publication_date_de", "Veröffentlicht am: 01.12.2026\n" + BODY,
     "Veröffentlicht am: 20.12.2026\n" + BODY),
    ("publication_date_iso", "Posted on 2026-12-01\n" + BODY, "Posted on 2026-12-20\n" + BODY),
    ("publication_date_words", "Date posted: December 1, 2026\n" + BODY,
     "Date posted: January 15, 2027\n" + BODY),
    ("job_number_id", "Job-ID: 12345\n" + BODY, "Job-ID: 98765\n" + BODY),
    ("job_number_reference", "Referenznummer: R-482211\n" + BODY, "Referenznummer: R-990001\n" + BODY),
    ("job_number_requisition", BODY + "\nRequisition ID: JR363445",
     BODY + "\nRequisition ID: JR400001"),
    ("relative_date_en", "Posted 3 Days Ago\n" + BODY, "Posted 30+ days ago\n" + BODY),
    ("relative_date_words", "Posted Today\n" + BODY, "Posted Yesterday\n" + BODY),
    ("relative_date_de", "Veröffentlicht vor 3 Tagen\n" + BODY,
     "Veröffentlicht vor 2 Wochen\n" + BODY),
    ("relative_and_absolute", "Online seit heute\n" + BODY, "Online seit 01.12.2026\n" + BODY),
    ("label_posting_date", "Posting date: 2026-12-01 " + BODY, "Posting date: 2026-12-02 " + BODY),
    ("label_veroeffentlichung", "Veröffentlichung: 01.12.2026 " + BODY,
     "Veröffentlichung: 02.12.2026 " + BODY),
    ("label_erschienen", "Erschienen am 01.12.2026 " + BODY, "Erschienen am 02.12.2026 " + BODY),
    ("ordinal_date", "Posted on December 1st, 2026 " + BODY, "Posted on December 2nd, 2026 " + BODY),
    ("job_number_brackets", "Job ID (4711) " + BODY, "Job ID (4712) " + BODY),
    ("job_number_vacancy", "Vacancy ID: 4711 " + BODY, "Vacancy ID: 4712 " + BODY),
    ("job_number_posting", "Posting ID: 47111 " + BODY, "Posting ID: 47112 " + BODY),
    ("job_number_hash", "Req #47111 " + BODY, "Req #47112 " + BODY),
    ("job_number_abbreviation", "Stellen-Nr.: 4711 " + BODY, "Stellen-Nr.: 4712 " + BODY),
    ("job_number_parts", "Kennziffer: DE-IT-2026/114 " + BODY,
     "Kennziffer: DE-IT-2027/115 " + BODY),
]

# (old, new, words that the list of differences must show)
COUNTED = [
    ("word_replaced", BODY, BODY.replace("Python", "Java"), ["python", "java"]),
    ("word_added", BODY, BODY.replace("5 years of Python", "5 years of professional Python"),
     ["professional"]),
    ("word_removed", BODY, BODY.replace(" and SQL", ""), ["sql"]),
    ("negation_added", "Remote work is possible.", "Remote work is not possible.", ["not"]),
    ("umlaut_is_a_letter", "Wir fordern Erfahrung.", "Wir fördern Erfahrung.", ["fördern"]),
    ("years_of_experience", BODY, BODY.replace("5 years", "8 years"), ["8"]),
    ("salary", "Gehalt: 65.000 Euro", "Gehalt: 55.000 Euro", ["55"]),
    ("start_date_is_not_publication_date", "Eintrittsdatum: 01.03.2027",
     "Eintrittsdatum: 01.09.2027", ["09"]),
    ("language_name_with_symbols", "Experience with C++ required", "Experience with C# required",
     ["c#"]),
    ("word_next_to_job_number", "Job-ID: 12345 Python", "Job-ID: 12345 Java", ["java"]),
    ("word_joined_to_job_number", "Job-ID: 12345/Python", "Job-ID: 12345/Java", ["java"]),
    ("sentence_after_label", "Unter Angabe der Kennziffer. 1000 Euro Bonus",
     "Unter Angabe der Kennziffer. 5000 Euro Bonus", ["5000"]),
    ("amount_after_referenz", "Referenz 100000 Euro Budget", "Referenz 200000 Euro Budget",
     ["200000"]),
]


@pytest.mark.parametrize("old,new", [c[1:] for c in NOT_COUNTED], ids=[c[0] for c in NOT_COUNTED])
def test_change_that_does_not_count(old, new):
    assert text.text_hash(old) == text.text_hash(new)
    assert text.text_changes(old, new) == []


@pytest.mark.parametrize("old,new,shown", [c[1:] for c in COUNTED], ids=[c[0] for c in COUNTED])
def test_change_that_counts_is_detected_and_shown(old, new, shown):
    assert text.text_hash(old) != text.text_hash(new)
    changes = text.text_changes(old, new)
    assert changes
    for word in shown:
        assert word in str(changes).lower()


@pytest.mark.parametrize("value", [
    "posted " + " " * 50_000 + "x", "kennziffer " + "-" * 50_000, "job id " + "a-" * 25_000,
    "posted " * 10_000, "<a" * 25_000,
], ids=["spaces", "dashes", "parts", "labels", "tags"])
def test_long_external_text_does_not_stop_the_process(value):
    """The text comes from other sites, so the time must not grow with its square."""
    start = time.perf_counter()
    text.normalize_text(value)
    assert time.perf_counter() - start < 1


def test_text_hash_is_sha256_of_the_normalized_text():
    normalized = text.normalize_text("<p>Senior   MÜLLER</p>")
    assert "müller" in normalized or "mueller" in normalized
    assert text.text_hash("<p>Senior   MÜLLER</p>") == hashlib.sha256(normalized.encode()).hexdigest()


# ── AC-17: company key, exact match and similar name ─────────────────────────

SAME_COMPANY = [
    ("dod_example", "X GmbH", "X Deutschland AG"),
    ("legal_form_gmbh_ag", "Acme GmbH", "Acme AG"),
    ("legal_form_se", "Acme SE", "Acme"),
    ("legal_form_gmbh_co_kg", "Acme GmbH & Co. KG", "Acme"),
    ("legal_form_inc_ltd", "Acme, Inc.", "Acme Ltd."),
    ("country_de", "Acme Deutschland GmbH", "Acme"),
    ("country_en", "Acme Germany", "Acme"),
    ("country_austria", "Acme Österreich GmbH", "Acme Austria"),
    ("country_switzerland", "Acme Schweiz AG", "Acme Switzerland"),
    ("letter_case", "ACME gmbh", "acme GmbH"),
    ("umlaut_case", "MÜLLER GmbH", "Müller Deutschland AG"),
    ("unicode_form_of_umlaut", "Müller GmbH", unicodedata.normalize("NFD", "Müller AG")),
    ("umlaut_as_two_letters", "Müller GmbH", "Mueller GmbH"),
    ("umlaut_as_two_letters_o", "Köhler AG", "Koehler AG"),
    ("accent", "Nestlé SA", "Nestle Deutschland AG"),
    ("country_poland_de", "Lidl Polen", "Lidl"),
    ("country_italy_de", "Lidl Italien", "Lidl"),
    ("country_france_de", "Lidl Frankreich", "Lidl"),
    ("country_netherlands_de", "Lidl Niederlande", "Lidl"),
    ("country_belgium_en", "BMW Belgium", "BMW AG"),
    ("country_luxembourg", "SAP Luxembourg", "SAP Luxemburg"),
    ("country_uk_de", "Bosch Großbritannien", "Bosch Ltd."),
    ("country_us_last", "SAP US Inc.", "SAP SE"),
    ("country_states", "SAP United States of America", "SAP SE"),
    ("legal_form_ek", "Otto e.K.", "Otto GmbH"),
    ("legal_form_ev_space", "Acme e. V.", "Acme e.V."),
    ("legal_form_sarl_accent", "Visa Sàrl", "Visa Inc."),
    ("legal_form_sarl_dots", "Visa S.à r.l.", "Visa Inc."),
    ("legal_form_spa", "Bosch S.p.A.", "Bosch GmbH"),
    ("legal_form_gesmbh", "Bosch GesmbH", "Bosch GmbH"),
    ("legal_form_gesmbh_dots", "Bosch Ges.m.b.H.", "Bosch GmbH"),
    ("legal_form_long", "Bosch Gesellschaft mit beschränkter Haftung", "Bosch GmbH"),
    ("legal_form_partg", "Muster PartG mbB", "Muster"),
    ("legal_form_ug", "Acme UG (haftungsbeschränkt)", "Acme GmbH"),
    ("legal_form_pl", "Acme Polska Sp. z o.o.", "Acme GmbH"),
]


@pytest.mark.parametrize("a,b", [c[1:] for c in SAME_COMPANY], ids=[c[0] for c in SAME_COMPANY])
def test_same_company_is_an_exact_match(a, b):
    assert companies.company_key(a) == companies.company_key(b) != ""
    assert companies.match_company(a, b) == "exact"


def test_umlaut_name_keeps_its_letters():
    assert companies.company_key("Müller GmbH") in ("müller", "mueller")
    assert companies.match_company("Müller GmbH", "Ller GmbH") != "exact"
    assert companies.match_company("Müller GmbH", "Möller GmbH") != "exact"


# The length of each name is 100, so the likeness is exactly the number of equal letters in percent.
@pytest.mark.parametrize("equal,expected", [(79, None), (80, "similar")], ids=["79pct", "80pct"])
def test_company_likeness_boundary(equal, expected):
    a = "a" * equal + "b" * (100 - equal)
    b = "a" * equal + "c" * (100 - equal)
    assert companies.match_company(a, b) == expected
    assert companies.match_company(b, a) == expected


def test_likeness_ignores_legal_form_and_country():
    # "abcde" and "abcdx" are 80% alike; the suffixes must not change that.
    assert companies.match_company("Abcde GmbH", "Abcdx Deutschland AG") == "similar"


@pytest.mark.parametrize("a,b", [
    ("Siemens AG", "Allianz SE"),
    ("Acme GmbH", "Globex GmbH"),
    ("Abc Deutschland GmbH", "Xyz Deutschland GmbH"),
], ids=["other_names", "same_legal_form", "same_country_and_form"])
def test_other_company_does_not_match(a, b):
    assert companies.match_company(a, b) is None


@pytest.mark.parametrize("name", [None, "", "   ", "GmbH", "Deutschland AG", "GmbH & Co. KG", "---"])
def test_empty_key_is_an_unknown_employer_not_a_match(name):
    assert not companies.company_key(name)
    assert companies.match_company(name, name) is None
    assert companies.match_company(name, "Acme GmbH") is None


# ── AC-23: similar job title ─────────────────────────────────────────────────

@pytest.mark.parametrize("equal,expected", [(79, False), (80, True)], ids=["79pct", "80pct"])
def test_title_likeness_boundary(equal, expected):
    a = "a" * equal + "b" * (100 - equal)
    b = "a" * equal + "c" * (100 - equal)
    assert roles.similar_titles(a, b) is expected
    assert roles.similar_titles(b, a) is expected


@pytest.mark.parametrize("a,b", [
    ("Technical Lead", "Technical Lead"),
    ("Technical Lead", "TECHNICAL   LEAD"),
    ("Technical Lead", "Technical Lead (m/w/d)"),
    ("Softwareentwickler", "Softwareentwicklerin"),
    ("Geschäftsführer", "GESCHÄFTSFÜHRER"),
    ("Koch (m/w/divers)", "Koch"),
    ("Koch (m,w,d)", "Koch"),
    ("Koch (m-w-d)", "Koch"),
    ("Koch [männlich/weiblich/divers]", "Koch"),
], ids=["identical", "case_and_spaces", "gender_marker", "female_form", "umlaut_case",
        "marker_word", "marker_commas", "marker_dashes", "marker_words"])
def test_similar_titles(a, b):
    assert roles.similar_titles(a, b) is True


@pytest.mark.parametrize("a,b", [
    ("Technical Lead", "Sales Manager"),
    ("Koch (m/w/d)", "Arzt (m/w/d)"),
    ("Koch (männlich/weiblich/divers)", "Arzt (männlich/weiblich/divers)"),
    ("", ""),
    (None, "Technical Lead"),
], ids=["other_role", "same_gender_marker", "same_marker_words", "both_empty", "missing"])
def test_titles_that_are_not_similar(a, b):
    assert roles.similar_titles(a, b) is False
