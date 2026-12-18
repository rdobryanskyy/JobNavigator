---
id: T6
layer: ports
deps: [T4, T5]
owner: Tech Lead
size: M
status: todo
---

# T6 — routes_feedback.py

**Feature:** [job-feedback](../spec.md) | **Layer:** ports
**Spec:** [spec.md §5 AC-01–AC-15](../spec.md#5-acceptance-criteria),
[spec.md §6.1 Security/privacy (rate limit, signal limit)](../spec.md#61-security--privacy)
**API contract:** [contracts/openapi.yaml](../contracts/openapi.yaml)
**SAD:** [sad.md §8 Crosscutting concepts](../sad.md#8-crosscutting-concepts)

## What to do

Create `backend/api/routes_feedback.py` as a FastAPI `APIRouter`. Implement every endpoint
in [contracts/openapi.yaml](../contracts/openapi.yaml). Follow the existing route pattern:
router → service call → return response schema.

### Endpoints to implement

**Feedback:**
- `POST /api/jobs/{job_id}/feedback` — save feedback, call `extract_signals()`, return extracted
  signals. If `fallback="note"`, call `set_note_only()` and return a note response.
  Rate limit: 10 requests/min per account (use the existing rate-limit helper).
- `GET /api/jobs/{job_id}/feedback` — list feedback for a job (account-scoped).
- `DELETE /api/jobs/{job_id}/feedback/{feedback_id}` — delete a feedback row.

**Signals:**
- `GET /api/signals` — list all signals for the account.
- `GET /api/signals/{signal_id}` — get one signal.
- `POST /api/signals/confirm` — persist a confirmed list of extracted signals.
  For each: check dedup via `signal_repo.find_duplicate()`; check active limit via
  `signal_domain.check_active_limit()`; create if not duplicate.
  Return per-signal result (saved / duplicate / limit_reached).
- `PATCH /api/signals/{signal_id}` — update `category` or `normalized_value`.
- `DELETE /api/signals/{signal_id}` — delete signal (cascades job_signals).
- `POST /api/signals/{signal_id}/toggle` — flip `enabled` flag.

**Batch re-score:**
- `POST /api/rescore` — trigger `run_batch_rescore()`. Return progress dict.
- `GET /api/rescore/status` — return last re-score result from in-process state (simple dict,
  no extra table).

**Job signals (badges):**
- `GET /api/jobs/{job_id}/signals` — list triggered signals for a job (account-scoped).

**Input validation:** Use `str_field()` from `backend/api/_input.py` for all text inputs.
**Error format:** Use the `Error` schema from [openapi.yaml](../contracts/openapi.yaml).
**Auth:** All endpoints use the existing Bearer token check.

## Acceptance criteria

Satisfies: [spec.md §5 AC-01–AC-15](../spec.md#5-acceptance-criteria).

## Definition of done

- `backend/api/routes_feedback.py` exists and exports a FastAPI `APIRouter`.
- Every endpoint in [openapi.yaml](../contracts/openapi.yaml) is implemented.
- Unit tests in `backend/tests/test_routes_feedback.py` use `TestClient` with mocked repos:
  - AC-01 happy path: POST feedback → 200 with extracted signals.
  - AC-02 empty text: POST feedback with empty text → 422.
  - AC-09 LLM fallback: POST feedback + mocked extractor returning `fallback="note"` → 200 with note message.
  - AC-07 dedup: POST confirm with duplicate signal → signal result shows `duplicate`.
  - AC-11 auth: requests with a different account → 403 or empty result.
  - Signal limit: confirm when count is 100 → `limit_reached`.
  - Rate limit: 11 feedback posts in a minute → 429.
- All tests pass.

## Files touched

- `backend/api/routes_feedback.py` (new)
- `backend/tests/test_routes_feedback.py` (new)
