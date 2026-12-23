"""Shapes of the JSON elements in an application package. Names follow openapi.yaml."""
from typing import TypedDict


class Question(TypedDict):
    question_id: str
    text: str
    required: bool
    options: list[str]
    kind: str | None
    country: str | None
    value: str | None
    source: str | None  # master_cv, verified_answer, model_draft, job_seeker
    verified_answer_id: str | None


class Consent(TypedDict):
    consent_id: str
    text: str
    required: bool | None  # None: not clear if the consent is mandatory
    accepted: bool


class Fact(TypedDict):
    fact_id: str
    text: str
    document: str  # cv, cover_letter, answer
    source: str | None  # master_cv, verified_answer
    source_ref: str | None


class OpenItem(TypedDict):
    kind: str
    ref_id: str
    suggested_answer: dict | None


# `form_structure`: what the form asks, before an answer exists

class FormQuestion(TypedDict):
    question_id: str
    text: str
    required: bool
    options: list[str]


class FormConsent(TypedDict):
    consent_id: str
    text: str
    required: bool | None


class FormStructure(TypedDict):
    questions: list[FormQuestion]
    consents: list[FormConsent]
