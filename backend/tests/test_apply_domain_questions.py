"""T5: the kind of a form question, its country and the answer option (AC-07, AC-08, AC-09, AC-32).

The contract of `backend.apply.domain.questions`:
- question_kind(text) -> an AnswerKind of openapi.yaml; "other" if the kind is not clear.
- question_country(text) -> ISO 3166-1 alpha-2; None if the question does not name one clear country.
- match_option(value, options) -> the option that is equal to the value; None if not one.

The module is imported at first use, so that each test fails on its own."""
import importlib
import time
import unicodedata

import pytest

from backend.countries import supported_countries


class _Lazy:
    """Import the module at first use, so that a test fails (not errors) without it."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, attr):
        return getattr(importlib.import_module(self._name), attr)


questions = _Lazy("backend.apply.domain.questions")


def _read(question):
    return questions.question_kind(question), questions.question_country(question)


# ── AC-07, AC-09, AC-32: the kinds that depend on a country ──────────────────

# (English, German) name of the country as it follows "in" or "for"
PLACES = {
    "DE": ("Germany", "Deutschland"),
    "US": ("the United States", "den USA"),
    "CH": ("Switzerland", "der Schweiz"),
}

# kind -> (English, German); {0} is the country
COUNTRY_KINDS = {
    "work_permit": (
        "Are you legally authorized to work in {0}?",
        "Haben Sie eine Arbeitserlaubnis für die Arbeit in {0}?"),
    "work_permit_type": (
        "What type of work permit do you have for {0}?",
        "Welche Art von Arbeitserlaubnis haben Sie für die Arbeit in {0}?"),
    "visa_sponsorship_now": (
        "Do you currently require visa sponsorship to work in {0}?",
        "Benötigen Sie derzeit ein Visum-Sponsoring, um in {0} zu arbeiten?"),
    "visa_sponsorship_future": (
        "Will you require visa sponsorship in the future to work in {0}?",
        "Werden Sie in Zukunft ein Visum-Sponsoring benötigen, um in {0} zu arbeiten?"),
}


@pytest.mark.parametrize("country", PLACES)
@pytest.mark.parametrize("lang", [0, 1], ids=["en", "de"])
@pytest.mark.parametrize("kind", COUNTRY_KINDS)
def test_country_kind_and_country(kind, lang, country):
    question = COUNTRY_KINDS[kind][lang].format(PLACES[country][lang])
    assert _read(question) == (kind, country), question


NO_COUNTRY = [
    ("work_permit", "Are you legally authorized to work?"),
    ("work_permit", "Haben Sie eine gültige Arbeitserlaubnis?"),
    ("work_permit", "Are you authorized to work in the country where this job is located?"),
    ("work_permit_type", "What type of work permit do you have?"),
    ("work_permit_type", "Welche Art von Arbeitserlaubnis haben Sie?"),
    ("visa_sponsorship_now", "Do you currently require visa sponsorship?"),
    ("visa_sponsorship_now", "Benötigen Sie derzeit ein Visum-Sponsoring?"),
    ("visa_sponsorship_future", "Will you require visa sponsorship in the future?"),
    ("visa_sponsorship_future", "Werden Sie in Zukunft ein Visum-Sponsoring benötigen?"),
]


@pytest.mark.parametrize("kind,question", NO_COUNTRY)
def test_question_without_country_has_no_country(kind, question):
    assert _read(question) == (kind, None)


@pytest.mark.parametrize("question", [
    "Will you now or in the future require visa sponsorship to work in the United States?",
    "Benötigen Sie jetzt oder in Zukunft ein Visum-Sponsoring für die Arbeit in Deutschland?",
])
def test_combined_sponsorship_question_never_gets_the_answer_for_now_only(question):
    assert questions.question_kind(question) in ("visa_sponsorship_future", "other")


# ── AC-07: the other kinds ───────────────────────────────────────────────────

OTHER_KINDS = [
    ("salary", "What are your salary expectations?"),
    ("salary", "Expected annual salary"),
    ("salary", "Was ist Ihre Gehaltsvorstellung?"),
    ("salary", "Gehaltswunsch (brutto pro Jahr)"),
    ("notice_period", "What is your notice period?"),
    ("notice_period", "Wie lang ist Ihre Kündigungsfrist?"),
    ("notice_period", "Wie lang ist Ihre Kuendigungsfrist?"),
    ("start_date", "When can you start?"),
    ("start_date", "Earliest possible start date"),
    ("start_date", "Ab wann können Sie anfangen?"),
    ("start_date", "Frühestmöglicher Eintrittstermin"),
    ("start_date", "Fruehestmoeglicher Eintrittstermin"),
    ("start_date", "Wann können Sie anfangen?"),
    ("start_date", "Wann koennen Sie fruehestens anfangen?"),
    ("start_date", "Gewünschtes Startdatum"),
    ("start_date", "When are you available to start?"),
    ("start_date", "How soon can you start?"),
    ("start_date", "Verfügbar ab"),
    ("start_date", "Verfuegbar ab"),
    ("language_level", "What is your level of Swedish?"),
    ("language_level", "Tschechischkenntnisse"),
    ("language_level", "What is your level of German?"),
    ("language_level", "How well do you speak English?"),
    ("language_level", "Wie gut sind Ihre Deutschkenntnisse?"),
    ("language_level", "Englischkenntnisse"),
    ("language_level", "Französischkenntnisse"),
    ("language_level", "Franzoesischkenntnisse"),
    ("fact", "Do you have a driver's license?"),
    ("fact", "Haben Sie einen Führerschein?"),
    ("fact", "Haben Sie einen Fuehrerschein?"),
    ("fact", "How many years of experience do you have with Python?"),
    ("fact", "Wie viele Jahre Erfahrung haben Sie mit Python?"),
    ("other", "Why do you want to work for us?"),
    ("other", "Warum möchten Sie bei uns arbeiten?"),
    ("other", "Tell us about a project you are proud of."),
    ("other", "Erzählen Sie uns von einem Projekt, auf das Sie stolz sind."),
]


@pytest.mark.parametrize("kind,question", OTHER_KINDS)
def test_kind_without_country(kind, question):
    assert _read(question) == (kind, None)


@pytest.mark.parametrize("country", PLACES)
@pytest.mark.parametrize("kind,en,de", [
    ("salary", "What are your salary expectations for this role in {0}?",
     "Was ist Ihre Gehaltsvorstellung für diese Stelle in {0}?"),
    ("notice_period", "What is your notice period for your job in {0}?",
     "Wie lang ist Ihre Kündigungsfrist für Ihre Stelle in {0}?"),
    ("start_date", "When can you start your job in {0}?",
     "Ab wann können Sie Ihre Stelle in {0} anfangen?"),
])
def test_other_kind_keeps_a_named_country(kind, en, de, country):
    for lang, template in enumerate((en, de)):
        question = template.format(PLACES[country][lang])
        assert _read(question) == (kind, country), question


@pytest.mark.parametrize("question", [
    "",
    "Sonstiges",
    "Anything else?",
    "What is your language level?",
    "Wie sind Ihre Sprachkenntnisse?",
    "What are your salary expectations and your notice period?",
    "Bitte nennen Sie Gehaltsvorstellung und Kündigungsfrist.",
    # a stored "yes" for the work permit must not answer these
    "Are you restricted in your right to work in Germany?",
    "Is your work permit limited?",
    "Ist Ihre Arbeitserlaubnis befristet?",
    "Haben Sie eine unbefristete Arbeitserlaubnis?",
    "Are you permitted to work night shifts in Germany?",
    "Are you allowed to work from home?",
    "Are you eligible to work weekends?",
    "Dürfen wir Ihre Daten speichern und damit arbeiten?",
    "Do you speak German and Czech?",
    "Sprechen Sie Deutsch und Schwedisch?",
    "Do you have skills in German tax law?",
    "What is your present salary?",
    "Jetziges Gehalt",
    "Momentanes Gehalt",
    "Gegenwärtiges Gehalt",
    "Salary at your former employer",
    "University start date",
    "Start date of your studies",
])
def test_unclear_kind_is_other(question):
    assert questions.question_kind(question) == "other"


def test_programming_language_is_not_a_language_level():
    assert questions.question_kind("What is your level of Java?") in ("fact", "other")


@pytest.mark.parametrize("variant", [
    str.upper,
    str.lower,
    lambda q: q.rstrip("?") + " *",
    lambda q: "  " + q.replace(" ", "  \n") + " ",
    lambda q: unicodedata.normalize("NFD", q),
], ids=["upper", "lower", "required_mark", "spaces", "nfd"])
def test_form_of_the_text_does_not_count(variant):
    question = "Benötigen Sie ein Visum-Sponsoring, um in Österreich zu arbeiten?"
    expected = ("visa_sponsorship_now", "AT")
    assert _read(question) == expected
    assert _read(variant(question)) == expected


# ── AC-09, AC-32: the country ────────────────────────────────────────────────

COUNTRY_NAMES = [
    ("DE", "Are you authorised to work in Germany?"),
    ("DE", "Haben Sie eine Arbeitserlaubnis für Deutschland?"),
    ("US", "Are you authorized to work in the US?"),
    ("US", "Are you authorized to work in the U.S.?"),
    ("US", "US work authorization"),
    ("US", "Are you eligible to work in the USA?"),
    ("US", "Are you authorized to work in the U.S. with a visa?"),
    ("US", "Are you authorized to work in US?"),
    ("US", "Do you have a valid US work permit?"),
    ("IS", "Dürfen Sie in Island arbeiten?"),
    ("IS", "Are you authorized to work in Iceland?"),
    ("DE", "Haben Sie eine Arbeitserlaubnis für die BRD?"),
    ("DE", "Thank you for your interest. Are you authorized to work in Germany?"),
    ("US", "Haben Sie eine Arbeitserlaubnis für die Vereinigten Staaten?"),
    ("AT", "Are you authorized to work in Austria?"),
    ("AT", "Haben Sie eine Arbeitserlaubnis für Österreich?"),
    ("AT", "Haben Sie eine Arbeitserlaubnis fuer Oesterreich?"),
    ("CH", "Arbeitserlaubnis Schweiz"),
    ("GB", "Are you authorized to work in the United Kingdom?"),
    ("GB", "Are you authorized to work in the UK?"),
    ("GB", "Dürfen Sie im Vereinigten Königreich arbeiten?"),
    ("GB", "Duerfen Sie im Vereinigten Koenigreich arbeiten?"),
    ("NL", "Haben Sie eine Arbeitserlaubnis für die Niederlande?"),
    ("CA", "Haben Sie eine Arbeitserlaubnis für Kanada?"),
    ("CA", "Are you legally authorized to work in Canada?"),
    ("PL", "Are you authorized to work in Poland?"),
    ("FR", "Haben Sie eine Arbeitserlaubnis für Frankreich?"),
    ("AU", "Are you authorized to work in Australia?"),
    ("IN", "Are you authorized to work in India?"),
]


@pytest.mark.parametrize("country,question", COUNTRY_NAMES)
def test_country_name(country, question):
    assert questions.question_country(question) == country


def test_each_supported_country_has_its_own_code():
    """A new country in the list needs no change of the system (AC-32)."""
    codes = {label: questions.question_country(f"Are you authorized to work in {label}?")
             for _, label in supported_countries()}
    bad = {label: code for label, code in codes.items()
           if not (code and len(code) == 2 and code.isalpha() and code.isupper())}
    assert bad == {}
    assert len(set(codes.values())) == len(codes), codes


@pytest.mark.parametrize("question", [
    "Are you authorized to work in the EU?",
    "Are you a citizen of a country outside the EU?",
    "Haben Sie eine Arbeitserlaubnis für die EU?",
    "Do you need a visa to work outside the US?",
    "Are you authorized to work outside of Germany?",
    "Benötigen Sie ein Visum für die Arbeit außerhalb Deutschlands?",
    "Benoetigen Sie ein Visum fuer die Arbeit ausserhalb Deutschlands?",
    "Are you allowed to work with us?",
    "ARE YOU ALLOWED TO WORK FOR US?",
    "Arbeitserlaubnis, Visum u.s.w. vorhanden?",
    "Arbeitserlaubnis, Visum U.S.W. vorhanden?",
    "Are you authorized to work in Germany or Austria?",
    "Are you authorized to work in Germany and Croatia?",
    "Are you authorized to work in the United States or Canada?",
    "Haben Sie eine Arbeitserlaubnis für Deutschland oder die Schweiz?",
    "Are you authorized to work in Germany or the U.S. with a visa?",
    "Are you authorized to work in Germany or in the U.S. where we have offices?",
    "Are you authorized to work in Germany or the Slovak Republic?",
    "Are you authorized to work in Germany or Puerto Rico?",
    "Are you authorized to work in Germany or Greenland?",
    "Are you authorized to work in Burma or Germany?",
    "Haben Sie eine Arbeitserlaubnis für Deutschland/AT/CH?",
    "Haben Sie eine Arbeitserlaubnis für Österreich und die BRD?",
    "Haben Sie eine Arbeitserlaubnis für Deutschland oder Island?",
    "Join US! Are you authorized to work?",
    "Tell US: are you authorized to work?",
    "About US: we build cars. Are you authorized to work?",
    "Follow US on LinkedIn. Are you authorized to work?",
    "Work With US: are you authorized to work?",
    "Contact US about your salary expectations",
    "Are you authorized to work on Staten Island?",
    "Are you authorized to work in Prince Edward Island?",
    "Are you authorized to work in Hawaii (Big Island)?",
    # the country is in a sentence about the company
    "We have offices in Poland. Are you authorized to work in the country of this job?",
    "Our company was founded in France. Are you authorized to work?",
    "Do you require sponsorship to work in the country of the job? Our parent company is in the USA.",
    "How good is your German?",
    "Wie gut ist Ihr Deutsch?",
])
def test_no_clear_country(question):
    assert questions.question_country(question) is None


@pytest.mark.parametrize("question", [
    "We are a US company. Are you authorized to work in Germany?",
    "Our headquarters is in the United States. Do you need a visa to work in Germany?",
    "Tell us: are you authorized to work in Germany?",
    "Wir sind ein US-Unternehmen. Haben Sie eine Arbeitserlaubnis für Deutschland?",
])
def test_us_in_a_question_about_germany_is_not_the_us(question):
    assert questions.question_country(question) in ("DE", None)


@pytest.mark.parametrize("words", ["ab wann ", "dürfen ", "dürfen sie ", "wann können sie ", "berechtigt "])
def test_long_external_text_is_not_slow_and_not_clear(words):
    start = time.perf_counter()
    assert _read(words * 8000) == ("other", None)
    assert time.perf_counter() - start < 1


# ── AC-07, AC-32: the answer option ──────────────────────────────────────────

MATCHES = [
    ("yes", ["Yes", "No"], "Yes"),
    ("no", ["Yes, with no restrictions", "No"], "No"),
    ("yes", ["Yes, from now on", "Yes."], "Yes."),
    ("Ja", ["  JA ", "Nein"], "  JA "),
    ("EU Blue Card", ["Work visa", "EU blue card *"], "EU blue card *"),
    ("Österreich", ["Deutschland", "österreich"], "österreich"),
    ("3 months", ["1 month", "3 months"], "3 months"),
    ("B2", ["B2+", "B2"], "B2"),
    ("< 3 years", ["> 3 years", "< 3 years"], "< 3 years"),
]


@pytest.mark.parametrize("value,options,expected", MATCHES)
def test_option_that_is_equal(value, options, expected):
    assert questions.match_option(value, options) == expected


NO_MATCHES = [
    ("yes", ["Yes, from now on", "No"]),
    ("no", ["Yes, from now on"]),
    ("no", ["Yes, with no restrictions", "Not yet"]),
    ("no", ["None", "Notice period"]),
    ("ja", ["Ja, ab sofort", "Nein"]),
    ("yes", ["Ja, ab sofort", "Nein"]),
    ("yes", ["Nein", "Vielleicht"]),
    ("Yes, from now on", ["Yes", "No"]),
    ("B2", ["B2+", "C1"]),
    ("< 3 years", ["> 3 years"]),
    ("yes", ["Yes", "YES."]),
    ("yes", []),
    ("", ["", "Yes"]),
    ("-", ["*", "Yes"]),
]


@pytest.mark.parametrize("value,options", NO_MATCHES)
def test_option_that_is_not_equal(value, options):
    assert questions.match_option(value, options) is None


def test_match_option_does_not_change_the_options():
    options = ["Yes", "No"]
    questions.match_option("no", options)
    assert options == ["Yes", "No"]


# ── Yes and no in two languages (AC-09) ──────────────────────────────────────

@pytest.mark.parametrize("value,options,expected", [
    ("yes", ["Ja", "Nein"], "Ja"),
    ("Nein", ["Yes", "No"], "No"),
    ("ja", ["Yes", "Ja"], "Ja"),
    ("yes", ["Ja, mit Visum", "Nein"], None),
    ("no", ["Ja", "Nein, noch nicht"], None),
])
def test_yes_and_no_are_equal_in_german_and_english(value, options, expected):
    from backend.apply.domain.questions import match_option
    assert match_option(value, options) == expected


@pytest.mark.parametrize("text,expected", [
    ("Do you need a visa?", True),
    ("Brauchen Sie ein Visum?", True),
    ("Will you require sponsorship?", True),
    ("x " * 3000 + "work permit?", True),
    ("What is your salary expectation?", False),
    ("Why do you want to work for us?", False),
    ("", False),
])
def test_a_permit_topic_is_found_without_a_clear_kind(text, expected):
    from backend.apply.domain.questions import has_permit_topic
    assert has_permit_topic(text) is expected
