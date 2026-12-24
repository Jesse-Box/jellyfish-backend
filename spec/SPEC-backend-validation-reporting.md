# Spec: backend-validation-reporting — V1

Module id: `backend-validation-reporting` (see `capability-map-validation.md`)
Status: proposed
Depends on: `backend-color-ids`

## Objective

Report **every** invalid entry in a request, not just the first.

Verified against production: posting four named colours where the second and fourth are
invalid returns `Invalid foregroundColor format at index 1: burgundy`. Fix that entry,
resubmit, and the API then reports `index 3`. A user with three bad colours submits three
times to discover them.

**Success looks like:** one request, one response listing every entry that failed and why.

## Behaviour

### The `errors` array

`error` keeps its current value and wording — the first failure, as prose. A new `errors`
array sits alongside it. Additive, so the deployed frontend keeps working untouched.

```json
{
  "error": "Invalid foregroundColor format at index 1: burgundy",
  "errors": [
    {
      "field": "foregroundColor",
      "id": "b2",
      "index": 1,
      "value": "burgundy",
      "message": "Invalid foregroundColor format: burgundy"
    }
  ],
  "status": "error"
}
```

- **`field`** — one of `colorFormat`, `backgroundColor`, `foregroundColor`, `body`.
- **`id`** — present only when that entry supplied one (see `backend-color-ids`).
- **`index`** — zero-based, matching the existing prose. Present for `foregroundColor` only.
- **`value`** — what was submitted. Omitted where there is no single offending value.
- **`message`** — the reason, **without** the positional clause. The prose in `error` says
  "at index 1"; the structured entry carries the position in `index` instead, so a consumer
  renders it against its own numbering rather than parsing it back out of a sentence.

`error` remains exactly the first entry's failure in its existing wording. Do not regenerate
it from the array — the existing tests pin those strings and they must not shift.

### What gets collected versus what short-circuits

**Collect all** of: every invalid `foregroundColor` entry.

**Short-circuit** on anything that makes the rest unknowable: a non-JSON body, a missing or
invalid `colorFormat`, a missing `backgroundColor` or `foregroundColor`, or a malformed
request shape. Without a valid `colorFormat` there is no rule to judge the colours against,
so reporting them would be noise.

`backgroundColor` failures are reported **alongside** foreground failures, not instead of
them. A user with a bad background and two bad colours should see all three.

This changes the documented validation order: step 8's background mismatch no longer returns
immediately. `error` must still carry the same first failure the old order produced, and
the existing order tests must still pass.

## Tech Stack

Inherits the repo. No new dependency.

## Commands

```
Test:       python3 -m pytest
Typecheck:  python3 -m mypy
Lint:       python3 -m ruff check .
Format:     python3 -m ruff format --check .
```

## Project Structure

```
src/validation.py   validators return a list of findings rather than the first message
src/app.py          assembles the response body from them
tests/test_validation_reporting.py   NEW
```

## Testing Strategy

Route-level through the Flask test client.

Required coverage:
- Four foregrounds with the second and fourth invalid: `errors` has two entries, with
  `index` 1 and 3. **This is the regression test for the sequential-reveal behaviour** and
  must fail against current `main`.
- A bad background and two bad foregrounds: all three reported in one response.
- `errors` entries carry `id` when ids were supplied, and omit it when not.
- `message` contains no positional clause, while `error` still does.
- **`error` is byte-identical to what current `main` returns**, for every existing error
  case. Assert this against the stored baseline and the existing error-message tests rather
  than by eye — it is the contract keeping the deployed frontend alive.
- Short-circuit cases produce a single-entry `errors` array, not a collection.
- A valid request has no `errors` key at all.
- The documented validation order still holds for `error`.

## Code Style

Match `src/validation.py`. The validators currently return `str | None`; returning a list of
structured findings is a signature change — annotate it, and keep the "no findings means
valid" convention rather than inventing a sentinel.

## Boundaries

**Always**
- Run all four gates before committing. Baseline: 519 tests plus whatever `backend-color-ids`
  added.
- Keep `error` byte-identical for every case that exists today.

**Ask first**
- Removing or rewording `error`.
- Changing which conditions short-circuit versus collect.
- Adding a field to `errors` beyond those specified.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Regenerate `error` from the `errors` array.
- Use `Any`, `type: ignore`, or weaken a test to reach green.
- `git add -A` from the repo root.

## Success Criteria

1. Multiple invalid foregrounds are all reported in one response, with correct `index`.
2. Background and foreground failures appear together.
3. `errors` entries carry `id` when supplied and `index` always, with `message` free of
   positional clauses.
4. `error` is byte-identical to current behaviour for every existing error case.
5. Short-circuit conditions report one entry, not a collection.
6. A valid request carries no `errors` key.
7. A test proving the sequential-reveal behaviour fails against current `main`.
8. All four gates pass.
9. Committed and pushed. No PR opened.

## Out of Scope (Deferred)

- Replacing `error` with `errors`. Tidier, needs coordinated deploys, revisit when no client
  reads `error`.
- Collecting failures that short-circuit today.
- Any frontend change — `frontend-validation-ux`.
