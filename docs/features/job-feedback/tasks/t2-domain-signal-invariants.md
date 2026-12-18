---
id: T2
layer: domain
deps: [T1]
owner: Tech Lead
size: S
status: todo
---

# T2 — Signal entity invariants

**Feature:** [job-feedback](../spec.md) | **Layer:** domain
**Spec:** [spec.md §5 AC-05, AC-07, AC-11, AC-14](../spec.md#5-acceptance-criteria)
**SAD:** [sad.md §8 Crosscutting concepts](../sad.md#8-crosscutting-concepts)

## What to do

Add pure-Python business-rule functions or model methods that do NOT touch the database.
Put them in `backend/analyzer/signal_domain.py` (new file, < 100 lines).

### Rules to encode

1. **Dedup check** (AC-07): two signals are duplicates when both `category` and `normalized_value`
   match exactly. This check is enforced in the application layer before the UNIQUE constraint
   fires in the database.

2. **Active signal filter** (AC-05, AC-08): only signals with `enabled = True` participate in
   scoring. Provide `is_active(signal) -> bool`.

3. **Penalty cap** (AC-14): `compute_penalty(matched_count: int) -> int`.
   Returns `min(matched_count * 20, 40)`.

4. **Account scoping guard** (AC-11): `assert_same_account(resource_account_id, caller_account_id)`.
   Raises `ValueError` when the IDs do not match.

5. **Active signal limit** (spec §6.1): `check_active_limit(active_count: int, limit: int = 100)`.
   Raises `ValueError("Signal limit reached")` when `active_count >= limit`.

## Acceptance criteria

Satisfies: [spec.md §5 AC-05, AC-07, AC-11, AC-14](../spec.md#5-acceptance-criteria).

## Definition of done

- `backend/analyzer/signal_domain.py` exists with all five rule functions.
- Unit tests in `backend/tests/test_signal_domain.py` cover:
  - Dedup: same category + value → True; different category or value → False.
  - Penalty cap: 1 match → 20, 2 matches → 40, 3 matches → 40.
  - Active limit: count=99 → passes, count=100 → raises.
  - Account guard: matching IDs → passes, different IDs → raises.
- All tests pass.

## Files touched

- `backend/analyzer/signal_domain.py` (new)
- `backend/tests/test_signal_domain.py` (new)
