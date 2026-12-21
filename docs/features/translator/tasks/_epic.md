---
feature: translator
size: S
route: quick
surfaces: [backend-service, web-frontend]
owner: "Tech Lead (Rostyslav Dobryanskyy)"
updated_at: "2026-12-21"
---

# Epic — translator

One-click translation of job descriptions inside the JobNavigator job feed.
No schema change. No translation history stored. Stateless per request.

## Upstream artifacts

| Artifact | Path |
|---|---|
| Spec (AC, NFR) | [spec.md](../spec.md) |
| SAD | [sad.md](../sad.md) |
| Data model | [data-model.md](../data-model.md) |
| OpenAPI contract | [contracts/openapi.yaml](../contracts/openapi.yaml) |
| ADR-0001 deep-translator | [adr/0001-use-deep-translator-with-google-translate.md](../adr/0001-use-deep-translator-with-google-translate.md) |
| ADR-0002 nh3 sanitize | [adr/0002-sanitize-translated-html-with-nh3.md](../adr/0002-sanitize-translated-html-with-nh3.md) |

## DAG

```mermaid
flowchart TD
    T1["T1 domain<br/>translator.py"] --> T2["T2 ports<br/>routes_translator.py"]
    T2 --> T3["T3 tests<br/>backend"]
    T4["T4 ui<br/>TranslateButton.jsx"] --> T5["T5 ui<br/>JobFeed integration"]
```

**Branch A** (backend): T1 → T2 → T3
**Branch B** (frontend): T4 → T5

Branches A and B run in parallel.

## Task list

| ID | Title | Layer | Deps | Size | ACs |
|---|---|---|---|---|---|
| T1 | Implement `translator.py` domain module | domain | — | S | AC-05 |
| T2 | Implement `routes_translator.py` and wire into `main.py` | ports | T1 | S | AC-01, AC-03, AC-04, AC-05, AC-06 |
| T3 | Write backend tests for translator | tests | T2 | M | AC-01, AC-03, AC-04, AC-05, AC-06, AC-07 |
| T4 | Implement `TranslateButton.jsx` component | ui | — | M | AC-01, AC-02, AC-03, AC-05, AC-06, AC-07, AC-08 |
| T5 | Integrate `TranslateButton` into `JobFeed.jsx` | ui | T4 | S | AC-01, AC-05 |
