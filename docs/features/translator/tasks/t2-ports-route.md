---
id: T2
layer: ports
deps: [T1]
acs: [AC-01, AC-03, AC-04, AC-05, AC-06]
size: S
estimate: 2h
owner: "Tech Lead (Rostyslav Dobryanskyy)"
status: todo
---

# T2 — Implement `routes_translator.py` and wire into `main.py`

## Goal

Create `backend/api/routes_translator.py`. Register the router in `backend/main.py`.
The route implements `POST /api/jobs/{job_id}/translate` as specified in
[contracts/openapi.yaml](../contracts/openapi.yaml).

## References

- [spec.md §5 AC-01, AC-03, AC-04, AC-05, AC-06](../spec.md#5-acceptance-criteria)
- [contracts/openapi.yaml `/api/jobs/{job_id}/translate`](../contracts/openapi.yaml)
- [sad.md §6](../sad.md#6-runtime-view) — runtime sequence: DB read → validate → translate → sanitize → return
- [sad.md §8](../sad.md#8-crosscutting-concepts) — HTTPException 503, input validation pattern

## Work items

1. Create `backend/api/routes_translator.py`:
   - Define `TranslateRequest(BaseModel)` with `target_lang: str` (minLength 2,
     maxLength 10).
   - Define `TranslateResponse(BaseModel)` with `translated_text: str` and
     `target_lang: str`.
   - Add `router = APIRouter(prefix="/api/jobs", tags=["translator"])`.
   - Implement `POST /{job_id}/translate`:
     - Use `Depends(get_db)` for the DB session and existing Bearer auth.
     - Query `Job` by `job_id` scoped to the current account. Return `404` if
       not found.
     - If `job.description` is `None` or empty, return `422` with
       `code=translator.description_empty`.
     - If `len(job.description) > 5000`, return `422` with
       `code=translator.description_too_long` and
       `details={max_length: 5000, actual_length: N}`.
     - Call `translator.translate(job.description, request.target_lang)`.
     - On `TranslationServiceError`, raise `HTTPException(503)` with
       `code=translator.service_unavailable`.
     - Return `TranslateResponse(translated_text=..., target_lang=...)`.
2. Register the router in `backend/main.py` with
   `app.include_router(translator_router)`.

## Definition of Done

- `GET /docs` shows the `POST /api/jobs/{job_id}/translate` endpoint.
- A request with a valid authenticated job returns `200` with
  `translated_text` and `target_lang`.
- An unauthenticated request is rejected `401` by existing middleware.
- A request for a missing job returns `404`.
- A request for a job with an empty description returns `422`.
- When `translator.translate()` raises `TranslationServiceError`, the route
  returns `503`.

## Files touched

- `backend/api/routes_translator.py` (new)
- `backend/main.py` (add `include_router`)
