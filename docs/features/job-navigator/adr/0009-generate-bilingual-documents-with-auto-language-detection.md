---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0009 — Generate bilingual documents with auto-language-detection

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The system generates Tailored CV and Cover Letter for each job. German job postings may be in German, English, or bilingual. The spec (AC-02) requires automatic language detection and bilingual generation (DE/EN). The Job Seeker can override the detected language. For bilingual postings, the default is German.

## Decision drivers

- AC-02: system auto-detects job language, generates documents in that language
- AC-02: Job Seeker can change document language before generation
- AC-02: for bilingual jobs, default is German
- DIN 5008 format for German Lebenslauf (spec §8 OQ)

## Considered options

1. **Auto-detect language + allow override + German default for bilingual** — the system uses language detection (from the AI provider or a lightweight classifier), applies language-specific templates (DIN 5008 for German, standard CV for English), and lets the Job Seeker override.
2. **Manual language selection only** — the Job Seeker picks the language each time.
3. **German only** — all documents in German.

## Decision outcome

**Chosen:** Option 1. Auto-detect + override. This minimizes manual work for the Job Seeker while keeping control. The German default for bilingual postings matches the German job market convention.

## Consequences

**Positive**
- Minimal manual work for the Job Seeker.
- Language-specific templates produce the correct format (DIN 5008 for DE, standard for EN).
- Override keeps the Job Seeker in control.

**Negative**
- Language detection accuracy depends on the AI provider or classifier.
- Two template sets (DE + EN) to maintain.
- DIN 5008 format requires specific layout constraints.

**Neutral**
- If a third language is needed later, a new template set can be added.

## Links

- Spec: [[../spec.md]] AC-02
- SAD: [[../sad.md]] §11
