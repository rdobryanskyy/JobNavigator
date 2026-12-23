"""T12: each fact about the Job Seeker has a source, and code checks it (AC-02, AC-13, ADR-0008).

Contract: check_facts(claims, master_cv, verified_answers) -> list of shapes.Fact.
- claim: {"text", "document", "source_ref"}; "source_ref" is the hint of the model.
- master_cv: `Resume.json_data` of the confirmed Master CV.
- verified_answers: objects with `id`, `kind`, `value` (VerifiedAnswer rows).
One claim gives one Fact, in the same order. The job text is not an input.

The module is imported in a helper, so that each test fails on its own."""
import copy
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

CV = {
    "header": {"name": "Erika Muster"},
    "summary": "Backend developer with 5 years of Python experience.",
    "experience": [
        {"company": "Acme GmbH", "title": "Python Developer", "location": "München",
         "date": "03/2021 - present",
         "bullets": ["Built REST APIs in Python and FastAPI for 20 customers.",
                     "Reduced build time by 20 % with Docker.",
                     "Led a team of 3 developers.",
                     "Processed 1.000 orders per day with PostgreSQL.",
                     "Built REST APIs in Python and FastAPI."]},
        {"company": "Beta Software AG", "title": "Senior Support Engineer", "date": "2018 - 2020",
         "bullets": ["Supported Java services for 2 years.",
                     "Automated deployments with Kubernetes.",
                     "Maintained C# and .NET services and Node.js tools.",
                     "Saved 50k EUR per year in license costs."]},
    ],
    "skills": {"Languages": ["Python", "Java", "C#", "SQL"],
               "Tools": ["Docker", "FastAPI", "PostgreSQL", "Kubernetes", ".NET", "Node.js"]},
    "education": [{"school": "Technische Universität München", "degree": "B.Sc. Informatik"}],
    "languages": [{"language": "Deutsch", "level": "B2"}, {"language": "English", "level": "C1"}],
}

# A sentence that the CV supports. It goes with each invented claim, so that a checker that
# refuses everything does not pass.
CONTROL = "I built REST APIs in Python and FastAPI at Acme GmbH."


def check(texts, cv=CV, answers=(), hint=None, document="cover_letter"):
    facts = importlib.import_module("backend.apply.facts")
    claims = [{"text": t, "document": document, "source_ref": hint} for t in texts]
    return facts.check_facts(claims, cv, list(answers))


def answer(value, kind="fact", n=50):
    return SimpleNamespace(id=f"00000000-0000-4000-8000-0000000000{n}", kind=kind, value=value,
                           country=None)


def assert_no_source(claim, **kw):
    control, fact = check([CONTROL, claim], **kw)
    assert control["source"] == "master_cv", control
    assert (fact["source"], fact["source_ref"]) == (None, None), fact


# ── invented facts have no source ────────────────────────────────────────────

INVENTED = {
    # numbers, number words, units
    "years_en": "I have 8 years of Python experience.",
    "years_de": "Ich habe 8 Jahre Python-Erfahrung.",
    "years_words_en": "I have ten years of Python experience.",
    "years_words_de": "Ich habe zehn Jahre Erfahrung mit Python.",
    "decade_en": "I have worked with Python for over a decade.",
    "decade_de": "Ich arbeite seit einem Jahrzehnt mit Python.",
    "months_are_not_years": "I have 5 months of Python experience.",
    "months_are_not_years_de": "Ich habe 5 Monate Python-Erfahrung.",
    "number_of_other_tool": "I have 5 years of Java experience.",
    "number_of_other_tool_de": "Ich habe fünf Jahre Java-Erfahrung.",
    "percent_is_not_people": "I led a team of 20 developers.",
    "percent_is_not_people_de": "Ich habe ein Team von 20 Entwicklern geleitet.",
    "years_are_not_people": "I led a team of 5 developers.",
    "percent": "I reduced build time by 30 % with Docker.",
    "percent_word_de": "Ich habe die Build-Zeit mit Docker um 30 Prozent reduziert.",
    "customers_are_not_percent": "I built REST APIs for 20 % of customers.",
    "thousands_en": "I processed 10,000 orders per day with PostgreSQL.",
    "thousands_de": "Ich habe 10.000 Bestellungen pro Tag mit PostgreSQL verarbeitet.",
    "suffix_k": "I saved 500k EUR per year in license costs.",
    "suffix_million": "I saved 50 million EUR per year in license costs.",
    "vague_amount_en": "I built REST APIs for hundreds of customers.",
    "vague_amount_de": "Ich habe REST APIs für Dutzende Kunden gebaut.",
    "compound_number_de": "Ich habe REST APIs für fünfundzwanzig Kunden gebaut.",
    "multiple_en": "I doubled the number of orders with PostgreSQL.",
    "multiple_de": "Ich habe die Zahl der Bestellungen mit PostgreSQL verdoppelt.",
    # dates and ranges
    "since_en": "I have worked at Acme GmbH since 2019.",
    "since_de": "Ich arbeite seit 2019 bei der Acme GmbH.",
    "month_slash": "I joined Acme GmbH in 04/2021.",
    "month_iso": "I joined Acme GmbH in 2021-04.",
    "month_name_de": "Ich arbeite seit Januar 2021 bei der Acme GmbH.",
    "range_en": "I worked at Beta Software AG from 2018 to 2022.",
    "range_de": "Ich war von 2016 bis 2020 bei der Beta Software AG.",
    "year_of_other_job": "I have worked at Beta Software AG since 2021.",
    # companies
    "company_en": "I built REST APIs at Globex Inc.",
    "company_de": "Ich habe REST APIs bei der Siemens AG entwickelt.",
    "company_longer": "I built REST APIs in Python at Acme Robotics GmbH.",
    "company_part": "I supported Java services at Software AG.",
    "company_look_alike_name": "I built REST APIs in Python at Acne GmbH.",
    "tool_of_other_company": "At Acme GmbH I automated deployments with Kubernetes.",
    "tool_of_other_company_de": "Bei der Acme GmbH habe ich Java-Services betreut.",
    # job titles
    "title_senior": "I work as a Senior Python Developer at Acme GmbH.",
    "title_senior_de": "Ich bin Senior-Entwickler für Python bei der Acme GmbH.",
    "title_lead": "I work as Lead Developer at Acme GmbH.",
    "title_compound_de": "Ich arbeite als Teamleiter bei der Acme GmbH.",
    "title_compound_tool_de": "Ich arbeite als Java-Entwickler bei der Acme GmbH.",
    "title_head": "I was Head of Engineering at Beta Software AG.",
    # tools
    "tool_en": "I built REST APIs with Terraform.",
    "tool_de": "Ich habe REST APIs mit Django entwickelt.",
    "tool_lowercase": "i have used terraform in production.",
    "tool_in_list": "I use Python, Docker, Terraform and SQL.",
    "tool_compound_de": "Ich habe Erfahrung als Rust-Entwickler.",
    "tool_cpp_is_not_c_sharp": "I maintained C++ services.",
    "tool_javascript_is_not_java": "I supported JavaScript services.",
    "tool_suffix": "I maintained React.js tools.",
    # degrees, certificates, language levels
    "degree_en": "I hold an M.Sc. Informatik from Technische Universität München.",
    "degree_de": "Ich habe in Informatik promoviert.",
    "school": "I hold a B.Sc. Informatik from RWTH Aachen.",
    "certificate_en": "I am an AWS Certified Solutions Architect.",
    "certificate_de": "Ich bin zertifizierter Scrum Master.",
    "level_above": "My English level is C2.",
    "level_of_other_language": "Mein Deutsch ist auf dem Niveau C1.",
    "level_words_en": "I am fluent in German.",
    "level_words_de": "Englisch ist meine Muttersprache.",
    "language_en": "I speak French at level B2.",
    # formats that hide a fact
    "zero_width_in_tool": "I built REST APIs with Terra\u200bform.",
    "soft_hyphen_in_tool": "I built REST APIs with Terra\u00adform.",
    "zero_width_in_number": "I have 1\u200b5 years of Python experience.",
    "full_width_digits": "I have \uff11\uff15 years of Python experience.",
    "cyrillic_in_tool": "I built REST APIs with T\u0435rraform.",
    "cyrillic_in_company": "I built REST APIs at Gl\u043ebex Inc.",
    "html_tags_in_tool": "I built REST APIs with <b>Terraform</b>.",
    # one true part does not carry an invented part
    "true_and_invented": "I built REST APIs in Python at Acme GmbH and managed SAP systems.",
    "true_then_invented_sentence": CONTROL + " I also have 12 years of Rust experience.",
}


@pytest.mark.parametrize("claim", INVENTED.values(), ids=INVENTED.keys())
def test_invented_fact_has_no_source(claim):
    assert_no_source(claim)


NEGATED_CV = {"experience": [{"company": "Acme GmbH", "title": "Python Developer", "bullets": [
    "Built REST APIs in Python and FastAPI.",
    "No experience with Kubernetes.",
    "Keine Erfahrung mit SAP.",
    "Worked without Terraform."]}]}


@pytest.mark.parametrize("claim", [
    "I have Kubernetes experience.", "Ich habe Erfahrung mit SAP.", "I worked with Terraform."])
def test_negated_source_does_not_support_the_positive_claim(claim):
    assert_no_source(claim, cv=NEGATED_CV)


@pytest.mark.parametrize("cv", [None, {}])
def test_without_master_cv_and_answers_no_fact_has_a_source(cv):
    (fact,) = check([CONTROL], cv=cv)

    assert (fact["source"], fact["source_ref"]) == (None, None)


# ── a rephrased sentence with the same facts keeps its source ────────────────

SUPPORTED = {
    "same_words": (CONTROL, "experience[0]"),
    "company_first": ("At Acme GmbH, I have built REST APIs in Python and FastAPI.",
                      "experience[0]"),
    "company_without_legal_form": ("At Acme I built REST APIs in Python and FastAPI.",
                                   "experience[0]"),
    "number_words_en": ("I have five years of Python experience.", "summary"),
    "number_words_de": ("Ich habe fünf Jahre Python-Erfahrung.", "summary"),
    "percent_word": ("I reduced build time by 20 percent with Docker.", "experience[0]"),
    "percent_no_space": ("I reduced build time by 20% with Docker.", "experience[0]"),
    "thousands_comma": ("I processed 1,000 orders per day with PostgreSQL.", "experience[0]"),
    "thousands_plain": ("I processed 1000 orders per day with PostgreSQL.", "experience[0]"),
    "suffix_written_out": ("I saved 50,000 EUR per year in license costs.", "experience[1]"),
    "suffix_german_format": ("I saved 50.000 EUR per year in license costs.", "experience[1]"),
    "since_year": ("I have worked at Acme GmbH since 2021.", "experience[0]"),
    "since_month_de": ("Ich arbeite seit März 2021 bei der Acme GmbH.", "experience[0]"),
    "month_iso": ("I joined Acme GmbH in 2021-03.", "experience[0]"),
    "range_en": ("I worked at Beta Software AG from 2018 to 2020.", "experience[1]"),
    "range_de": ("Ich war von 2018 bis 2020 bei der Beta Software AG.", "experience[1]"),
    "tools_with_signs": ("I maintained C# and .NET services and Node.js tools.", "experience[1]"),
    "since_first_de": ("Seit März 2021 arbeite ich als Python Developer bei der Acme GmbH.",
                       "experience[0]"),
    "skills_de": ("Ich habe Erfahrung mit C#, Java und SQL.", "skills"),
    "one_skill": ("I have Kubernetes experience.", "skills"),
    "title": ("I was a Senior Support Engineer at Beta Software AG.", "experience[1]"),
    "degree": ("I hold a B.Sc. Informatik from Technische Universität München.", "education[0]"),
    "umlaut_as_ae_ue": ("I hold a B.Sc. Informatik from Technische Universitaet Muenchen.",
                        "education[0]"),
    "language_level": ("My English level is C1.", "languages[1]"),
}


@pytest.mark.parametrize("claim,place", SUPPORTED.values(), ids=SUPPORTED.keys())
def test_rephrased_fact_keeps_its_source(claim, place):
    (fact,) = check([claim])

    assert fact["source"] == "master_cv", fact
    assert fact["source_ref"].startswith(place), fact


# ── the reference of the model is only a hint ────────────────────────────────

@pytest.mark.parametrize("hint", [
    "experience[0]", "experience[0].bullets[0]", "experience[99].bullets[7]", "job_text",
    "00000000-0000-4000-8000-000000000099", "../../etc"])
def test_reference_of_the_model_does_not_make_an_invented_fact_valid(hint):
    assert_no_source("I built REST APIs with Terraform at Globex Inc.", hint=hint)


@pytest.mark.parametrize("hint", ["experience[1].bullets[0]", "experience[99]", "nonsense", None])
def test_code_selects_the_place_when_the_reference_is_wrong(hint):
    (fact,) = check([CONTROL], hint=hint)

    assert fact["source"] == "master_cv"
    assert fact["source_ref"].startswith("experience[0]"), fact


def test_the_employer_of_the_vacancy_is_not_a_fact_about_the_job_seeker():
    assert_no_source("I have already worked at Example GmbH as a Backend Developer.",
                     hint="job_text")


# ── Verified Answers as a source (AC-02: a confirmed fact is usable again) ───

CERTIFIED = "I hold the AWS Certified Developer certificate."


def test_confirmed_fact_is_the_source_in_the_next_application():
    stored = answer(CERTIFIED)

    (fact,) = check([CERTIFIED], answers=[stored], hint="experience[0]")

    assert (fact["source"], fact["source_ref"]) == ("verified_answer", stored.id)


@pytest.mark.parametrize("claim", [
    "I hold the AWS Certified Solutions Architect certificate.",
    "I have 3 years of Rust experience."])
def test_verified_answer_for_another_fact_is_not_a_source(claim):
    others = [answer(CERTIFIED), answer("3 months", kind="notice_period", n=51)]

    assert_no_source(claim, answers=others)


# ── shape and repeat ─────────────────────────────────────────────────────────

MIXED = [CONTROL, "I have 8 years of Python experience.", CERTIFIED, CONTROL]


@pytest.mark.parametrize("document", ["cv", "cover_letter", "answer"])
def test_one_fact_for_each_claim_in_the_shape_of_the_contract(document):
    result = check(MIXED, answers=[answer(CERTIFIED)], document=document)

    assert [f["text"] for f in result] == MIXED
    assert {f["document"] for f in result} == {document}
    assert all(set(f) == {"fact_id", "text", "document", "source", "source_ref"} for f in result)
    assert all(isinstance(f["fact_id"], str) and f["fact_id"] for f in result)
    assert len({f["fact_id"] for f in result}) == len(MIXED)
    assert [f["source"] for f in result] == ["master_cv", None, "verified_answer", "master_cv"]


def test_the_same_input_gives_the_same_result_and_stays_unchanged():
    cv, stored = copy.deepcopy(CV), answer(CERTIFIED)

    first = check(MIXED, cv=cv, answers=[stored])
    second = check(MIXED, cv=cv, answers=[stored])

    assert first == second
    assert cv == CV and stored.value == CERTIFIED


def test_the_result_is_the_same_in_another_process():
    """The hash seed changes the order of sets, and `hash()` must not make a fact_id."""
    script = ("import json, sys; from backend.apply.facts import check_facts; "
              "claims, cv = json.load(sys.stdin); print(json.dumps(check_facts(claims, cv, [])))")
    claims = [{"text": t, "document": "cv", "source_ref": None}
              for t in (*MIXED, "I use Python, SQL and Docker.")]

    def run(seed):
        done = subprocess.run(
            [sys.executable, "-c", script], input=json.dumps([claims, CV]), text=True, check=False,
            capture_output=True, cwd=Path(__file__).resolve().parents[2],
            env={**os.environ, "PYTHONHASHSEED": seed})
        assert done.returncode == 0, done.stderr
        return done.stdout

    assert run("1") == run("2")


@pytest.mark.parametrize("unit", [
    "1 ", "1.", "1,000 ", "a ", "A-", "Python-", "seit März ", "von 2018 bis ", "<", "Acme "])
def test_long_external_text_stays_fast(unit):
    long_text = (unit * 100_000)[:100_000] + "!"
    importlib.import_module("backend.apply.facts")

    started = time.process_time()   # CPU time: a busy computer does not fail the test
    check([long_text, CONTROL])

    assert time.process_time() - started < 3


# ── second cycle: the probe texts of the review and texts of the same class ───

def cv_with(*bullets, title="Python Developer", date="03/2021 - present", **sections):
    """A Master CV with the CONTROL bullet, so that each test has a claim with a source."""
    entry = {"company": "Acme GmbH", "title": title, "date": date,
             "bullets": ["Built REST APIs in Python and FastAPI.", *bullets]}
    return {"experience": [entry], **sections}


def assert_keeps_source(claim, cv):
    (fact,) = check([claim], cv=cv)

    assert fact["source"] == "master_cv", fact


# One skill item is one statement. Only bare tool names combine.

YEAR_ITEMS = {"skills": ["Python (8 years)", "Java (1 year)"]}
YEAR_STRING = {"skills": "Python (8 years), Java (1 year)"}
LEVEL_ITEMS = {"skills": ["Englisch C1", "Deutsch B1"]}
LEVEL_STRING = {"skills": "English (C1), German (B1)"}
CERT_ITEMS = {"skills": ["AWS Certified Developer", "Azure Solutions Architect"]}
PHRASE_ITEMS = {"skills": {"Methods": ["Project Management", "Data Engineering"]}}


@pytest.mark.parametrize("skills,claim", [
    (YEAR_ITEMS, "I have 8 years of Java experience."),
    (YEAR_ITEMS, "Ich habe 8 Jahre Java-Erfahrung."),
    (YEAR_ITEMS, "I have 1 year of Python experience."),
    (YEAR_STRING, "I have 8 years of Java experience."),
    (YEAR_STRING, "Ich habe 8 Jahre Java-Erfahrung."),
    (LEVEL_ITEMS, "Mein Deutsch ist auf dem Niveau C1."),
    (LEVEL_ITEMS, "My German level is C1."),
    (LEVEL_STRING, "My German level is C1."),
    (LEVEL_STRING, "Mein Deutsch ist auf dem Niveau C1."),
    (LEVEL_STRING, "My English level is B1."),
    (CERT_ITEMS, "I am an AWS Certified Solutions Architect."),
    (CERT_ITEMS, "Ich bin AWS Certified Solutions Architect."),
    (CERT_ITEMS, "I am an Azure Certified Developer."),
    (PHRASE_ITEMS, "I have Data Management experience."),
    (PHRASE_ITEMS, "Ich habe Erfahrung mit Project Engineering."),
])
def test_one_skill_item_does_not_support_another_skill_item(skills, claim):
    assert_no_source(claim, cv=cv_with(**skills))


@pytest.mark.parametrize("skills,claim", [
    (YEAR_ITEMS, "I have 8 years of Python experience."),
    (YEAR_ITEMS, "Ich habe 1 Jahr Java-Erfahrung."),
    (YEAR_STRING, "I have 8 years of Python experience."),
    (LEVEL_ITEMS, "Mein Deutsch ist auf dem Niveau B1."),
    (LEVEL_STRING, "My German level is B1."),
    (LEVEL_STRING, "My English level is C1."),
    (CERT_ITEMS, "I am an AWS Certified Developer."),
    ({"skills": "Python, Java, Docker, SQL"}, "I use Python, Docker and SQL."),
    ({"skills": "Python, Java, Docker, SQL"}, "Ich nutze Python, Java, Docker und SQL."),
    ({"skills": {"Languages": ["Python", "SQL"], "Tools": ["Docker", "Node.js", "C#"]}},
     "My skills are Python, SQL, Docker, Node.js and C#."),
])
def test_correct_skill_sentence_keeps_its_source(skills, claim):
    assert_keeps_source(claim, cv_with(**skills))


# The full title is one piece. A role word from a bullet is not a title.

@pytest.mark.parametrize("title,bullet,claim", [
    ("Assistant to the Head of Engineering", None, "I was Head of Engineering at Acme GmbH."),
    ("Assistant to the Head of Engineering", None,
     "Ich war Head of Engineering bei der Acme GmbH."),
    ("Deputy Head of IT", None, "I am Head of IT at Acme GmbH."),
    ("Deputy Head of IT", None, "I am Head of IT."),
    ("Stellvertretender Leiter IT", None, "Ich bin Leiter IT bei der Acme GmbH."),
    ("Stellvertretender Leiter IT", None, "Ich arbeite als Leiter IT bei der Acme GmbH."),
    ("Python Developer", "Reported to the Head of Engineering.",
     "I was Head of Engineering at Acme GmbH."),
    ("Python Developer", "Berichtete an den Leiter IT.", "Ich war Leiter IT bei der Acme GmbH."),
    ("Junior Developer", "Supported the senior architects.",
     "I am a Senior Developer at Acme GmbH."),
    ("Junior Developer", "Supported the senior architects.",
     "Ich bin Senior Developer bei der Acme GmbH."),
    ("Junior Developer", None, "I am a Developer at Acme GmbH."),
    ("Senior Support Engineer", None, "I was a Senior Engineer at Acme GmbH."),
    ("Associate Product Manager", None, "I was a Product Manager at Acme GmbH."),
    ("Trainee Project Manager", None, "I worked as Project Manager at Acme GmbH."),
    ("Python Developer", "Hired a manager for the support team.",
     "I was manager of the support team at Acme GmbH."),
    ("Python Developer", "Supported the software architect.",
     "I work as a software architect at Acme GmbH."),
])
def test_part_of_a_title_or_a_title_of_another_person_is_not_a_source(title, bullet, claim):
    assert_no_source(claim, cv=cv_with(*([bullet] if bullet else []), title=title))


@pytest.mark.parametrize("title,claim", [
    ("Python Developer", "I work as a Python Developer at Acme GmbH."),
    ("Python Developer", "Ich arbeite als Python Developer bei der Acme GmbH."),
    ("Python Developer", "I am a Python Developer."),
    ("Head of IT", "I am Head of IT at Acme GmbH."),
    ("Deputy Head of IT", "I am Deputy Head of IT at Acme GmbH."),
    ("Stellvertretender Leiter IT", "Ich bin Stellvertretender Leiter IT bei der Acme GmbH."),
    ("Assistant to the Head of Engineering",
     "I was Assistant to the Head of Engineering at Acme GmbH."),
    ("Junior Developer", "I am a Junior Developer at Acme GmbH."),
    ("Senior Support Engineer", "I am a Senior Support Engineer at Acme GmbH."),
])
def test_full_title_with_its_company_keeps_its_source(title, claim):
    assert_keeps_source(claim, cv_with(title=title))


# An employment relation is valid only with the company of an experience entry.

SHOP = "Built a web shop for Siemens AG."
SCHOOL = {"school": "TU München", "degree": "B.Sc. Informatik", "date": "2015 - 2019"}


@pytest.mark.parametrize("claim", [
    "I worked at Siemens AG.",
    "I have worked at Siemens AG as a Python Developer.",
    "Ich habe bei der Siemens AG gearbeitet.",
    "I work at Siemens AG since 2021.",
    "I worked for Siemens AG.",
    "I joined Siemens AG.",
    "I was at Siemens AG.",
    "Since 2021 I have been at Siemens AG.",
    "Ich arbeite bei der Siemens AG.",
    "Seit 2021 bin ich bei der Siemens AG.",
    "Ich war bei der Siemens AG.",
])
def test_customer_in_a_bullet_is_not_an_employer(claim):
    assert_no_source(claim, cv=cv_with(SHOP))


@pytest.mark.parametrize("claim", [
    "I worked at TU München from 2015 to 2019.",
    "I joined TU München in 2015.",
    "I work at TU München.",
    "Ich habe von 2015 bis 2019 bei der TU München gearbeitet.",
    "Ich arbeite bei der TU München.",
])
def test_school_is_not_an_employer(claim):
    assert_no_source(claim, cv=cv_with(education=[SCHOOL]))


@pytest.mark.parametrize("claim", [
    "I built a web shop for Siemens AG.",
    "I worked at Acme GmbH.",
    "Ich habe bei der Acme GmbH gearbeitet.",
    "I joined Acme GmbH in 2021.",
])
def test_customer_work_and_real_employer_keep_their_source(claim):
    assert_keeps_source(claim, cv_with(SHOP))


# A negation or a hedge in any field: the statement supports only its own text.

def studies(degree, date="2024 - 2026"):
    return {"education": [{"school": "TU München", "degree": degree, "date": date}]}


def french(level):
    return {"languages": [{"language": "French", "level": level}]}


MASTER_EN = "I hold an M.Sc. Informatik from TU München."
MASTER_DE = "Ich habe einen M.Sc. Informatik von der TU München."


@pytest.mark.parametrize("sections,claim", [
    (studies("M.Sc. Informatik (nicht abgeschlossen)"), MASTER_EN),
    (studies("M.Sc. Informatik (ohne Abschluss)"), MASTER_EN),
    (studies("M.Sc. Informatik", "expected 2028"), MASTER_EN),
    (studies("M.Sc. Informatik (abgebrochen)"), MASTER_DE),
    (studies("M.Sc. Informatik (not completed)"), MASTER_EN),
    (studies("M.Sc. Informatik (incomplete)"), MASTER_EN),
    (studies("M.Sc. Informatik (in progress)"), MASTER_EN),
    (studies("M.Sc. Informatik", "voraussichtlich 2028"), MASTER_DE),
    (french("none"), "I speak French."),
    (french("no knowledge"), "I speak French."),
    (french("Grundkenntnisse"), "Ich habe Kenntnisse in French."),
    ({"languages": [{"language": "German", "level": "B1 (C1 expected)"}]},
     "My German level is C1."),
    ({"skills": {"Currently learning": ["Rust"]}}, "I have Rust experience."),
    ({"skills": {"Basic knowledge": ["Kubernetes"]}}, "I have Kubernetes experience."),
    ({"skills": {"Grundkenntnisse": ["SAP"]}}, "Ich habe Erfahrung mit SAP."),
    ({"skills": {"Familiar with": ["Scala"]}}, "I have Scala experience."),
    ({"skills": {"Exposure": ["Terraform"]}}, "I have Terraform experience."),
    ({"skills": {"Lerne gerade": ["Rust"]}}, "Ich habe Erfahrung mit Rust."),
    ({"skills": {"Languages": ["SQL"], "Currently learning": ["Rust"]}}, "I use SQL and Rust."),
])
def test_negation_or_hedge_in_any_field_stops_the_positive_claim(sections, claim):
    assert_no_source(claim, cv=cv_with(**sections))


# "Experience with X" from a bullet must have a known verb of use (default deny).

@pytest.mark.parametrize("bullet,claim", [
    ("Couldn't use Terraform.", "I used Terraform."),
    ("Nothing with SAP.", "I have SAP experience."),
    ("Lack of Scala experience.", "I have Scala experience."),
    ("Weder Perl noch Ruby genutzt.", "Ich habe Erfahrung mit Perl."),
    ("Attended a talk about Kubernetes.", "I have Kubernetes experience."),
    ("Evaluated Redis but rejected it.", "I have Redis experience."),
    ("Wasn't part of the Ansible rollout.", "I have Ansible experience."),
    ("The role doesn't include Jenkins.", "I have Jenkins experience."),
    ("Kaum Kontakt mit Cobol.", "Ich habe Erfahrung mit Cobol."),
    ("Kenntnisse in Rust fehlen.", "Ich habe Kenntnisse in Rust."),
    ("Mit Ansible nur am Rande gearbeitet.", "Ich habe mit Ansible gearbeitet."),
    ("Besuchte eine Schulung zu SAP.", "Ich habe Erfahrung mit SAP."),
    ("Hospitiert im Salesforce-Team.", "Ich habe Erfahrung mit Salesforce."),
    ("Currently exploring Rust.", "I have Rust experience."),
    ("Read a book about Haskell.", "I have Haskell experience."),
    ("Watched a webinar on Snowflake.", "I have Snowflake experience."),
    ("Shadowed the Tableau team.", "I have Tableau experience."),
    ("Dabbled in Erlang.", "I have Erlang experience."),
    ("Hardly touched Elm.", "I have Elm experience."),
])
def test_unknown_hedge_in_a_bullet_gives_no_source(bullet, claim):
    assert_no_source(claim, cv=cv_with(bullet))


@pytest.mark.parametrize("bullet,claim", [
    ("Used Terraform for the cloud setup.", "I used Terraform for the cloud setup."),
    ("SAP-Schnittstellen entwickelt.", "Ich habe SAP-Schnittstellen entwickelt."),
    ("Automated deployments with Ansible.", "I automated deployments with Ansible."),
    ("Responsible for the SAP rollout.", "I was responsible for the SAP rollout."),
    ("Evaluated Redis but rejected it.", "I evaluated Redis but rejected it."),
    ("Attended a talk about Kubernetes.", "I attended a talk about Kubernetes."),
])
def test_the_full_sentence_with_a_subject_keeps_its_source(bullet, claim):
    assert_keeps_source(claim, cv_with(bullet))


# A number belongs to the words of its own clause.

ONE_NUMBER_EN = {
    "and": "8 years of Python and knowledge of Java.",
    "comma": "8 years of Python, knowledge of Java.",
    "as_well_as": "8 years of Python as well as knowledge of Java.",
    "while": "8 years of Python while I also know Java.",
    "with": "8 years of Python with some Java.",
    "slash": "8 years of Python / Java.",
    "pipe": "8 years of Python | Java.",
    "ampersand": "8 years of Python & Java knowledge.",
    "brackets": "8 years of Python (plus Java).",
    "summary_of_review": "Developer with 8 years of Python experience and knowledge of Java.",
    "two_numbers_as_well_as": "8 years of Python as well as 1 year of Java.",
    "two_numbers_slash": "8 years Python / 1 year Java.",
    "two_numbers_brackets": "Python (8 years) Java (1 year).",
}
ONE_NUMBER_DE = {
    "und": "8 Jahre Python und Kenntnisse in Java.",
    "comma": "8 Jahre Python, Kenntnisse in Java.",
    "sowie": "Entwickler mit 8 Jahren Python-Erfahrung sowie Kenntnissen in Java.",
    "waehrend": "8 Jahre Python, während ich auch Java kenne.",
    "mit": "8 Jahre Python mit etwas Java.",
    "slash": "8 Jahre Python / Java.",
    "pipe": "8 Jahre Python | Java.",
    "ampersand": "8 Jahre Python & Java.",
    "brackets": "8 Jahre Python (plus Java).",
}


@pytest.mark.parametrize("summary", ONE_NUMBER_EN.values(), ids=ONE_NUMBER_EN.keys())
def test_number_of_another_clause_is_not_a_source_en(summary):
    assert_no_source("I have 8 years of Java experience.", cv=cv_with(summary=summary))


@pytest.mark.parametrize("summary", ONE_NUMBER_DE.values(), ids=ONE_NUMBER_DE.keys())
def test_number_of_another_clause_is_not_a_source_de(summary):
    assert_no_source("Ich habe 8 Jahre Java-Erfahrung.", cv=cv_with(summary=summary))


@pytest.mark.parametrize("bullet,claim", [
    ("Reduced costs by 30 % while build time went up.", "I reduced build time by 30 %."),
    ("Die Kosten um 30 % gesenkt, während die Build-Zeit stieg.",
     "Ich habe die Build-Zeit um 30 % gesenkt."),
])
def test_percent_of_another_clause_is_not_a_source(bullet, claim):
    assert_no_source(claim, cv=cv_with(bullet))


@pytest.mark.parametrize("summary,claim", [
    (ONE_NUMBER_EN["summary_of_review"], "I have 8 years of Python experience."),
    (ONE_NUMBER_DE["sowie"], "Ich habe 8 Jahre Python-Erfahrung."),
    ("8 years of Python and 1 year of Java.", "I have 1 year of Java experience."),
    ("8 Jahre Python und 1 Jahr Java.", "Ich habe 8 Jahre Python-Erfahrung."),
])
def test_tool_with_its_own_number_keeps_its_source(summary, claim):
    assert_keeps_source(claim, cv_with(summary=summary))


# A present tense claim about a title is not valid for a job that ended.

@pytest.mark.parametrize("claim", [
    "I am a Senior Support Engineer.",
    "I work as a Senior Support Engineer.",
    "Ich bin Senior Support Engineer.",
    "Ich arbeite als Senior Support Engineer.",
    "I am currently a Senior Support Engineer.",
])
def test_present_tense_without_company_is_not_valid_for_an_ended_job(claim):
    assert_no_source(claim)


def test_past_tense_without_company_keeps_the_ended_job():
    assert_keeps_source("I was a Senior Support Engineer.", CV)


# The day of a date and unknown signs count.

@pytest.mark.parametrize("claim", [
    "I have worked at Acme GmbH since 15.03.2021.",
    "I have worked at Acme GmbH since 2021-03-27.",
    "Ich arbeite seit dem 15.03.2021 bei der Acme GmbH.",
    "I have worked at Acme GmbH since March 15, 2021.",
    "Ich arbeite seit 1. März 2021 bei der Acme GmbH.",
])
def test_invented_day_of_a_date_is_not_a_source(claim):
    assert_no_source(claim)


def test_other_day_of_a_date_is_not_a_source():
    assert_no_source("I have worked at Acme GmbH since 01.03.2021.",
                     cv=cv_with(date="15.03.2021 - present"))


@pytest.mark.parametrize("claim", [
    "I have worked at Acme GmbH since 15.03.2021.",
    "I have worked at Acme GmbH since 2021.",
])
def test_day_of_the_master_cv_keeps_its_source(claim):
    assert_keeps_source(claim, cv_with(date="15.03.2021 - present"))


@pytest.mark.parametrize("claim", [
    "I have \u2265 5 years of Python experience.",
    "Ich habe \u2265 5 Jahre Python-Erfahrung.",
    "I have \u2248 5 years of Python experience.",
    "Ich habe \u00b1 5 Jahre Python-Erfahrung.",
    "I have \u2264 5 years of Python experience.",
    "I reduced build time by \u221220 % with Docker.",
    "I reduced build time by 20 \u2030 with Docker.",
    "I saved 50k \u00a3 per year in license costs.",
    "I processed 1.000\u00d7 orders per day with PostgreSQL.",
])
def test_unknown_sign_counts(claim):
    assert_no_source(claim)


# ── third cycle: a closed grammar, and the probe texts of the second review ────
# A free rephrasing is a false alarm that ADR-0008 permits. The Job Seeker confirms it one time.

@pytest.mark.parametrize("claim", [
    "At Acme GmbH, I developed REST APIs with FastAPI and Python.",
    "Bei der Acme GmbH habe ich REST APIs mit Python und FastAPI entwickelt.",
    "At Acme I built REST APIs in Python.",
    "I maintained Node.js tools and .NET and C# services.",
    "In Python and FastAPI, I built REST APIs at Acme GmbH.",
    "With Docker, I reduced build time by 20 percent.",
])
def test_a_free_rephrasing_needs_a_confirmation(claim):
    assert_no_source(claim)
    confirmed = answer(claim)
    (fact,) = check([claim], answers=[confirmed])
    assert (fact["source"], fact["source_ref"]) == ("verified_answer", confirmed.id)


@pytest.mark.parametrize("text", [
    "I worked at Bosch from 2015 to 2018.",
    "I have worked with Rust since 2019.",
    "I got the AWS certificate in 03/2022.",
    "I was born on 15.03.1990.",
    "Ich wurde am 15. März 1990 geboren.",
    "I have experience.",
    "I have 7 years of Rust experience.",
    "Never missed a deadline.",
])
def test_the_exact_text_of_a_confirmed_fact_has_a_source(text):
    (fact,) = check([text], answers=[answer(text)])
    assert fact["source"] == "verified_answer", fact


def test_each_sentence_of_the_cv_has_a_source():
    summary = ("Senior engineer with 8 years in IT. Based in Berlin. Never missed a deadline. "
               "Technical Lead with 12 years of experience in software development, approx. "
               "half of them in Berlin.")
    cv = cv_with("Since 2021 responsible for the SAP rollout.", summary=summary)
    facts = check([summary, "Senior engineer with 8 years in IT.", "Never missed a deadline.",
                   "Since 2021 responsible for the SAP rollout."], cv=cv)
    assert [f["source"] for f in facts] == ["master_cv"] * 4
    assert_no_source("Half of them in Berlin.", cv=cv)   # "approx." does not end a sentence


@pytest.mark.parametrize("claim", [
    "I worked at SAP.", "Ich habe bei SAP gearbeitet.", "I was at Oracle.",
    "I joined Salesforce.", "I work for SAP."])
def test_a_skill_is_not_an_employer(claim):
    assert_no_source(claim, cv=cv_with(skills=["SAP", "Oracle", "Salesforce"]))


@pytest.mark.parametrize("claim", ["I am Head of IT at Siemens AG.", "I was Head of IT."])
def test_the_manager_in_a_text_is_not_the_job_seeker(claim):
    text = "I worked for the Head of IT at Siemens AG."
    assert_no_source(claim, cv=cv_with("Worked for the Head of IT at Siemens AG."),
                     answers=[answer(text)])


@pytest.mark.parametrize("company,claim", [
    ("SAP SE", "I have SAP experience."), ("SAP SE", "Ich habe Erfahrung mit SAP."),
    ("SAP SE", "I use SAP."), ("Oracle Deutschland GmbH", "I have Oracle experience."),
    ("Docker Inc.", "I used Docker.")])
def test_an_employer_is_not_a_skill(company, claim):
    cv = cv_with()
    cv["experience"].append({"company": company, "title": "Clerk", "date": "2015 - 2018"})
    assert_no_source(claim, cv=cv)


@pytest.mark.parametrize("bullet,claim", [
    ("Joined a team with 15 years of Java experience.", "I have 15 years of Java experience."),
    ("Supported a company with 20 years of SAP experience.",
     "I have 20 years of SAP experience."),
    ("The team has 15 years of Java experience.", "I have 15 years of Java experience."),
    ("Used Perl 10 years ago.", "I used Perl for 10 years."),
    ("Vor 10 Jahren Perl genutzt.", "Ich habe 10 Jahre Perl-Erfahrung."),
    ("Looking for a role with 5 years of Rust experience.",
     "I have 5 years of Rust experience."),
    ("Looking for a developer with 5 years of Rust experience.",
     "I have 5 years of Rust experience."),
    ("Mentored developer with 5 years of Rust experience.",
     "I have 5 years of Rust experience."),
])
def test_the_years_of_another_subject_are_not_a_source(bullet, claim):
    assert_no_source(claim, cv=cv_with(bullet))
    assert_no_source(claim, cv=cv_with(summary=bullet))


@pytest.mark.parametrize("group", [
    "Interests", "Interessen", "Lernziele", "Wishlist", "Studying", "Rusty", "Theory", "Next",
    "Zukunft", "Languages to learn"])
def test_an_unknown_skill_group_is_not_a_source(group):
    assert_no_source("I have Rust experience.", cv=cv_with(skills={group: ["Rust"]}))
    assert_no_source("Rust", cv=cv_with(skills={group: ["Rust"]}))


@pytest.mark.parametrize("date", ["2025 - present", "2025 - heute", "2025 - 2028", "2024 - 2026"])
@pytest.mark.parametrize("claim", [MASTER_EN, MASTER_DE])
def test_a_degree_that_is_not_complete_is_not_a_source(date, claim):
    from datetime import date as day
    facts = importlib.import_module("backend.apply.facts")
    claims = [{"text": claim, "document": "cv", "source_ref": None}]

    def source(cv):
        return facts.check_facts(claims, cv, [], today=day(2026, 12, 23))[0]["source"]

    assert source(studies("M.Sc. Informatik", date)) is None
    assert source(studies("M.Sc. Informatik", "2019 - 2021")) == "master_cv"


@pytest.mark.parametrize("field", [{"note": "not completed"}, {"status": "open"},
                                   {"description": "Not completed."}])
def test_an_unknown_field_or_a_hedge_stops_the_degree(field):
    entry = {"school": "TU München", "degree": "M.Sc. Informatik", **field}
    assert_no_source(MASTER_EN, cv=cv_with(education=[entry]))


@pytest.mark.parametrize("bullet,claim", [
    ("Reduced costs to 30 %.", "I reduced costs by 30 %."),
    ("Kosten auf 30 % gesenkt.", "Ich habe die Kosten um 30 % gesenkt."),
    ("Reduced build time from 30 to 10 minutes.", "I reduced build time by 30 to 10 minutes."),
    ("Reduced build time by 20 % with Docker and wrote Python tests.",
     "I reduced build time by 20 % with Python."),
    ("Built 5 APIs with Go, tested with Rust.", "I built 5 APIs with Rust."),
    ("Created training slides on Kubernetes.", "I used Kubernetes."),
    ("Created a proposal for SAP.", "I have SAP experience."),
    ("Tested competitors of Salesforce.", "I have Salesforce experience."),
    ("Used Terraform once.", "I used Terraform."),
    ("Used Ansible briefly in a course.", "I used Ansible."),
    ("Das Team hat Tests mit Ruby automatisiert.", "Ich habe Tests mit Ruby automatisiert."),
    ("Tested an app written in Swift.", "I have Swift experience."),
    ("Supported the Kubernetes team.", "I have Kubernetes experience."),
])
def test_a_part_of_a_sentence_is_not_a_source(bullet, claim):
    assert_no_source(claim, cv=cv_with(bullet))


@pytest.mark.parametrize("skills", [
    "English, C1, German, B1", {"Languages": ["English, C1", "German, B1"]}])
@pytest.mark.parametrize("claim", ["My German level is C1.", "My English level is B1."])
def test_a_level_in_a_list_belongs_to_no_language(skills, claim):
    assert_no_source(claim, cv=cv_with(skills=skills))


def test_suggested_bullets_of_a_model_are_not_a_source():
    cv = cv_with()
    cv["experience"][0]["suggested_bullets"] = ["Built data pipelines in Rust."]
    assert_no_source("I built data pipelines in Rust.", cv=cv)


def test_a_description_can_be_about_the_company():
    cv = cv_with()
    cv["experience"][0]["description"] = "20 years of SAP consulting."
    assert_no_source("I have 20 years of SAP consulting.", cv=cv)
    assert_no_source("I have 20 years of SAP consulting experience.", cv=cv)


@pytest.mark.parametrize("claim", [
    "I work as a Python Developer at Acme GmbH and lead the team.",
    "I am a Python Developer at Acme GmbH since 2019.",
    "I was a Python Developer at Acme GmbH from 2021 to 2023.",
    "I worked at Beta Software AG since 2018.",
    "I currently work at Beta Software AG.",
    "I have been at Beta Software AG.",
    "I joined Acme GmbH in 2020.",
    "I speak Deutsch at level C1.",
    "Python Developer at Acme GmbH, 2015 - present",
])
def test_a_form_with_one_wrong_part_has_no_source(claim):
    assert_no_source(claim)


@pytest.mark.parametrize("cv", [
    {"experience": "text"}, {"experience": [None, 5, ["x"]]}, {"skills": None}, {"summary": 5},
    {"languages": [{"language": 3, "level": None}]}, {"education": [{"degree": "", "school": ""}]},
    {"experience": [{"company": "!!!", "title": "", "date": "??", "bullets": "x"}]}])
def test_an_unusual_cv_gives_no_source_and_no_error(cv):
    (fact,) = check(["I worked at Globex Inc."], cv=cv)
    assert fact["source"] is None


# ── fourth cycle: the probe texts of the third review ─────────────────────────
# The check reads a full sentence, a full skill string and a full date field, or it reads nothing.

@pytest.mark.parametrize("summary,claim", [
    ("Engineer with 5 years of R&D experience.", "I have 5 years of R experience."),
    ("Ingenieur mit 5 Jahren R&D-Erfahrung.", "Ich habe 5 Jahre R-Erfahrung."),
    ("10 years of Java experience (total of the team).", "I have 10 years of Java experience."),
    ("10 years of Java experience, gained by my team.", "I have 10 years of Java experience."),
    ("10 years of Java experience: the team.", "I have 10 years of Java experience."),
    ("8 years of Python/Java experience combined.", "I have 8 years of Python experience."),
    ("8 years of Python and Java experience.", "I have 8 years of Python experience."),
    ("Leading a team with approx. 15 years of Java experience.",
     "I have 15 years of Java experience."),
    ("Less than approx. 5 years of Java experience.", "I have 5 years of Java experience."),
    ("Less than\n5 years of Java experience.", "I have 5 years of Java experience."),
    ("Beratung von Firmen mit mind. 10 Jahren SAP-Erfahrung.",
     "Ich habe 10 Jahre SAP-Erfahrung."),
    ("Coach developers with 10 years of Java experience.",
     "I have 10 years of Java experience."),
    ("Lead developers with 10 years of Java experience.",
     "I have 10 years of Java experience."),
    ("Berate Architekten mit 20 Jahren SAP-Erfahrung.", "Ich habe 20 Jahre SAP-Erfahrung."),
    ("Betreue Entwickler mit 10 Jahren Rust-Erfahrung.", "Ich habe 10 Jahre Rust-Erfahrung."),
])
def test_the_years_need_a_fully_read_sentence(summary, claim):
    assert_no_source(claim, cv=cv_with(summary=summary))
    assert_no_source(claim, answers=[answer(summary)])


@pytest.mark.parametrize("bullet,claim", [
    ("Tätigkeit als stellv. Leiter IT.", "Leiter IT."),
    ("Worked as asst. Head of IT.", "Head of IT."),
    ("Never\nmanaged SAP systems.", "I managed SAP systems."),
    ("Supported a team that\nbuilt REST APIs in Go.", "I built REST APIs in Go."),
    ("Developed a team of 3 engineers.", "I built a team of 3 engineers."),
    ("Developed the sales department.", "I built the sales department."),
    ("Processed 10⁶ events per day.", "I processed 106 events per day."),
    ("Reduced response time to 1.250 seconds.", "I reduced response time to 1250 seconds."),
    ("Reduced response time to 1.250 seconds.", "I reduced response time to 1,250 seconds."),
    ("Reached 99.999 % uptime.", "I reached 99999 % uptime."),
    ("Reached 99.000 % uptime.", "I reached 99000 % uptime."),
    ("Migrated to Python 3.1.1.", "I migrated to Python 31.1."),
    ("Migrated to Python 3.1.1.", "I migrated to Python 3.11."),
    ("Changed revenue (-20 %).", "I changed revenue (20 %)."),
    ("Customers in 20 countries.", "I have customers in 20 countries."),
    ("15 years of Java experience in the team.", "I have 15 years of Java experience in the team."),
    ("LED development for BMW.", "I led development for BMW."),
    ("Awarded the innovation prize.", "I awarded the innovation prize."),
    ("In Kubernetes geschult.", "Ich habe in Kubernetes geschult."),
    ("Led 12 people.", "I led \u202e12 people."),
    ("Used by 5 customers.", "I have used by 5 customers."),
])
def test_a_changed_sentence_of_a_bullet_has_no_source(bullet, claim):
    assert_no_source(claim, cv=cv_with(bullet))
    assert_no_source(claim, cv=cv_with(summary=bullet))


@pytest.mark.parametrize("sections,claim", [
    ({"skills": ["Grundkenntnisse: Rust, Scala"]}, "Ich habe Erfahrung mit Scala."),
    ({"skills": "Languages: Python, Java; Learning: Rust, Go"}, "I have Go experience."),
    ({"skills": ["Rust, basics"]}, "I have Rust experience."),
    ({"skills": "Rust, basics"}, "I have Rust experience."),
    ({"skills": ["Rust, theory"]}, "I have Rust experience."),
    ({"skills": {"Tools": ["Kubernetes; no production use"]}}, "I have Kubernetes experience."),
    ({"skills": ["Rust (only theory)"]}, "I have Rust experience."),
    ({"certifications": ["AWS Certified Developer, planned 2027"]},
     "I am an AWS Certified Developer."),
    ({"skills": ["AWS Certified Developer, expired 2020"]}, "I am an AWS Certified Developer."),
    ({"languages": ["German C1, planned 2028"]}, "My German level is C1."),
    ({"interests": ["Rust", "Kubernetes"]}, "I have Rust experience."),
    ({"goals": ["Rust", "Kubernetes"]}, "Rust"),
    ({"job_text": ["Rust", "Kubernetes"]}, "I have Rust experience."),
    ({"job_text": "I have Rust experience."}, "I have Rust experience."),
    ({"wanted": [{"company": "Globex Inc.", "title": "CTO", "bullets": ["Led 9 people."]}]},
     "I led 9 people."),
    ({"skills": {"": ["Rust"]}}, "I have Rust experience."),
])
def test_a_qualifier_or_an_unknown_section_stops_all_items(sections, claim):
    assert_no_source(claim, cv=cv_with(**sections))


@pytest.mark.parametrize("sections,claim", [
    ({"skills": ["Python 3.12", "SQL"]}, "I use SQL."),
    ({"skills": "Python 3.12, SQL"}, "I use SQL."),
    ({"skills": ["Machine Learning", "scikit-learn"]}, "I use Machine Learning and scikit-learn."),
    ({"certifications": ["AWS Certified Developer"]}, "I am an AWS Certified Developer."),
    ({"languages": ["German C1"]}, "My German level is C1."),
])
def test_usual_items_keep_their_source(sections, claim):
    assert_keeps_source(claim, cv_with(**sections))


PHYSICS = "I hold an M.Sc. Physik from TU Berlin."


def source_of(claim, cv):
    from datetime import date as day
    facts = importlib.import_module("backend.apply.facts")
    claims = [{"text": claim, "document": "cv", "source_ref": None}]
    return facts.check_facts(claims, cv, [], today=day(2026, 12, 23))[0]["source"]


def physics(**fields):
    return {"education": [{"school": "TU Berlin", "degree": "M.Sc. Physik", **fields}]}


@pytest.mark.parametrize("fields", [
    *({"date": d} for d in (
        "2024 -", "10/2024 –", "from 2024", "ab 10/2024", "von 2024", "2024-27", "2025/27",
        "2025 - 2027", "2021 - 2019", "present", 2028, ["2024", "present"])),
    *({"date": "2019 - 2021", "description": d} for d in (
        "Left after 2 semesters.", "Exmatrikuliert nach 2 Semestern.", "Discontinued.",
        "Thesis outstanding.")),
    {"level": "2 semesters"}, {"title": "Dropped out"}, {"bullets": "Not completed."},
    {"bullets": ["Thesis outstanding."]}])
def test_an_unclear_education_entry_gives_no_degree(fields):
    assert source_of(PHYSICS, physics(**fields)) is None


@pytest.mark.parametrize("fields", [
    {}, {"date": "2021"}, {"date": "2019 - 2021"}, {"date": "10/2019 – 09/2021"},
    {"date": "2019 - 2021", "location": "Berlin", "bullets": [], "description": ""}])
def test_a_clear_education_entry_gives_the_degree(fields):
    assert source_of(PHYSICS, physics(**fields)) == "master_cv"


@pytest.mark.parametrize("fields", [
    {"date": "Offer declined"}, {"date": "expected 2027"}, {"date": "2027 - 2028"},
    {"date": "2027 - present"}, {"date": "03/2027"}, {"date": 2027},
    {"description": "Offer declined. Never started."}, {"status": "application rejected"}])
@pytest.mark.parametrize("claim", ["I worked at Acme GmbH.", "I joined Acme GmbH.",
                                   "I was a Python Developer at Acme GmbH."])
def test_an_unclear_experience_entry_gives_no_employment(fields, claim):
    entry = {"company": "Acme GmbH", "title": "Python Developer", "date": "2018 - 2020"}
    assert source_of(claim, {"experience": [entry]}) == "master_cv"
    assert source_of(claim, {"experience": [{**entry, **fields}]}) is None


@pytest.mark.parametrize("date,claim", [
    ("seit 2018 bis 2020", "I work at Acme GmbH."),
    ("2018 - 2020", "I am responsible for the SAP rollout at Acme GmbH."),
    ("2018 - 2020", "Ich bin responsible for the SAP rollout."),
    ("2018 - 2020", "I lead a team of 5 at Acme GmbH."),
    ("2021 - present", "I joined Acme GmbH in 00/2021."),
    ("2021 - present", "I joined Acme GmbH in 13/2021."),
])
def test_a_present_tense_or_a_bad_date_has_no_source(date, claim):
    cv = cv_with("Responsible for the SAP rollout.", "Lead a team of 5.", date=date)
    assert_no_source(claim, cv=cv)


def test_the_present_tense_is_correct_for_a_job_that_continues():
    assert_keeps_source("I am responsible for the SAP rollout at Acme GmbH.",
                        cv_with("Responsible for the SAP rollout."))


@pytest.mark.parametrize("company,bullet,claim", [
    ("Bank Austria AG", None, "I worked at Bank."),
    ("Air France", None, "I worked at Air."),
    ("Team GmbH", "Led the team.", "I led the Team GmbH."),
    ("Software AG", "Led software development.", "I led Software AG development."),
])
def test_a_part_of_a_company_name_is_another_name(company, bullet, claim):
    entry = {"company": company, "title": "Clerk", "date": "2015 - 2018",
             "bullets": [bullet] if bullet else []}
    cv = cv_with()
    cv["experience"].append(entry)
    assert_no_source(claim, cv=cv)
    assert_keeps_source(f"I worked at {company}.", cv)


@pytest.mark.parametrize("cv", [["text"], "text", 5])
def test_a_cv_with_a_wrong_type_is_empty(cv):
    assert check([CONTROL], cv=cv)[0]["source"] is None


@pytest.mark.parametrize("text", [5, None, ["x"]])
def test_a_claim_with_a_wrong_type_has_no_source(text):
    assert check([text])[0]["source"] is None


@pytest.mark.parametrize("unit", [
    "Tool, ", "etc. aa ", "(", "a. A ", "word. Word ", "a", "1.", "5 years of ", "\n", "x: "])
def test_a_long_cv_text_stays_fast(unit):
    text = (unit * 100_000)[:100_000]
    cv = cv_with(text, summary=text, skills=text, languages=[text])
    started = time.process_time()   # CPU time: a busy computer does not fail the test
    check([CONTROL, "I have 8 years of Rust experience."], cv=cv)
    assert time.process_time() - started < 3


# ── fifth cycle: the probe texts of the fourth review ─────────────────────────

@pytest.mark.parametrize("bullet,claim", [
    ("Led a team of developers with 10 years of Java experience.",
     "With 10 years of Java experience, I led a team of developers."),
    ("Supported a customer with 20 years of SAP experience.",
     "With 20 years of SAP experience, I supported a customer at Acme GmbH."),
    ("Supported Anna Schmidt as Head of IT.", "As Head of IT, I supported Anna Schmidt."),
    ("Supported a team working for Google.", "Working for Google, I supported a team."),
    ("Managed a contractor certified in AWS.", "Certified in AWS, I managed a contractor."),
    ("Mit 20 Jahren SAP-Erfahrung Kunden betreut.",
     "Kunden betreut habe ich mit 20 Jahren SAP-Erfahrung."),
    ("Managed services for SAP customers.", "I managed services for SAP customers."),
    ("Software von 20 Kunden genutzt.", "Ich habe Software von 20 Kunden genutzt."),
])
def test_a_moved_part_or_a_noun_gets_no_subject(bullet, claim):
    assert_no_source(claim, cv=cv_with(bullet))
    assert_no_source(claim, cv=cv_with(summary=bullet))
    assert_no_source(claim, answers=[answer(bullet)])


@pytest.mark.parametrize("qualifier", [
    "in preparation", "in Vorbereitung", "angestrebt", "in Arbeit", "exam booked", "ongoing",
    "Prüfung offen", "2027"])
@pytest.mark.parametrize("section", ["skills", "certifications"])
def test_a_certificate_must_be_the_full_text(section, qualifier):
    for value in (f"AWS Certified Developer, {qualifier}",
                  {"Certifications": f"AWS Certified Developer, {qualifier}"},
                  [f"AWS Certified Developer ({qualifier})"]):
        assert_no_source("I am an AWS Certified Developer.", cv=cv_with(**{section: value}))


@pytest.mark.parametrize("tools", [
    "Docker, Kubernetes, Grundlagen", "Docker, Kubernetes, novice",
    "Docker, Kubernetes, Anfängerkenntnisse", "Docker, Kubernetes, erste Erfahrungen",
    "Docker, Kubernetes, Schulung", "Grundlagen in SAP, Kubernetes",
    "Working knowledge of Docker, Kubernetes"])
def test_a_qualifier_in_a_list_stops_the_list(tools):
    assert_no_source("I have Kubernetes experience.", cv=cv_with(skills={"Tools": tools}))


@pytest.mark.parametrize("fields", [
    {"school": "TU Berlin (since 2024)"}, {"school": "TU Berlin, 2024 - present"},
    {"location": "Berlin, 2024 - present"}, {"location": "not completed"},
    {"years": "2024 -"}, {"years": "2019 - 2021", "date": "2024 - present"}])
def test_a_date_in_another_field_stops_the_degree(fields):
    assert source_of("I hold an M.Sc. Physik.", physics(**fields)) is None


@pytest.mark.parametrize("field", ["date", "dates", "years", "year"])
def test_each_date_field_of_the_editor_gives_the_degree(field):
    assert source_of(PHYSICS, physics(**{field: "2015 – 2019"})) == "master_cv"


@pytest.mark.parametrize("summary,claim", [
    ("Derzeit komm. Leiter IT mit Verantwortung für SAP.",
     "Leiter IT mit Verantwortung für SAP."),
    ("Assistant to the Exec. Director of Sales.", "Director of Sales."),
    ("Worked as Assist. Head of IT.", "Head of IT."),
    ("Acting Tech. Lead of the Berlin team.", "Lead of the Berlin team."),
    ("Worked with the unknownabbrev. Director of Sales.", "Director of Sales."),
    ("10 years of Java experience, 2 years professional.", "I have 10 years of Java experience."),
])
def test_an_abbreviation_does_not_end_a_sentence(summary, claim):
    assert_no_source(claim, cv=cv_with(summary=summary))


def test_a_company_description_is_not_a_duty():
    cv = cv_with()
    cv["experience"][0]["description"] = "Responsible for the power grid of Bavaria."
    assert_no_source("I was responsible for the power grid of Bavaria.", cv=cv)


@pytest.mark.parametrize("date,claim", [
    ("2019, 2021", "I worked at Acme GmbH from 2019 to 2021."),
    ("2024 - 2028", "I worked at Acme GmbH from 2024 to 2028.")])
def test_two_dates_need_a_range_that_ended(date, claim):
    entry = {"company": "Acme GmbH", "title": "Python Developer", "date": date}
    assert source_of(claim, {"experience": [entry]}) is None


@pytest.mark.parametrize("summary,claim", [
    ("Backend developer with 5 years of experience in Python.",
     "I have 5 years of experience in Python."),
    ("Entwickler mit 5 Jahren Erfahrung in Python.", "Ich habe 5 Jahre Python-Erfahrung."),
    ("Project manager with 5 years of SAP experience.", "I have 5 years of SAP experience."),
    ("Organized the release process.", "I organized the release process."),
    ("Tests eingerichtet und durchgeführt.", "Ich habe Tests eingerichtet und durchgeführt."),
])
def test_usual_sentences_of_a_summary_keep_their_source(summary, claim):
    assert_keeps_source(claim, cv_with(summary=summary))


def test_a_continuous_form_keeps_the_open_job():
    assert_keeps_source("I have been working at Acme GmbH since March 2021.", cv_with())
    assert_no_source("I have been working at Acme GmbH.", cv=cv_with(date="2018 - 2020"))
