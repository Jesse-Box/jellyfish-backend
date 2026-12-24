# Spec: backend-color-ids — V1

Module id: `backend-color-ids` (see `capability-map-validation.md`)
Status: proposed
Depends on: nothing. First in the build order.

## Objective

Let a client attach an id to each foreground colour and get it back on the matching result,
so a response entry can be tied to the input that produced it without counting positions.

Today `results` is purely positional: entry N corresponds to `foregroundColor[N]`. That is
fragile for any client whose list can be reordered or have entries removed — and
`jellyfish-frontend-web/src/Form/index.tsx:312` keys its foreground list by array index
while supporting removal, so entry identity already shifts under React when one is removed.

**Success looks like:** posting `[{"id": "a1", "value": "#ff0000"}]` returns a result
carrying `"id": "a1"`.

This exists mainly so `backend-validation-reporting` can say *which* colour failed rather
than *where* it was.

## Behaviour

### Accepted request shapes

All three remain valid. This is additive; nothing that works today stops working.

```
"#ff0000"                                          scalar
["#ff0000", "#00ff00"]                             list of strings
[{"id": "a1", "value": "#ff0000"}, ...]            list of objects
```

Mixing strings and objects in one list is **rejected** with a 400. Allowing it would mean
some results carry ids and others do not, which gives a consumer no reliable rule.

### Id rules

- A string, non-empty after stripping. Anything else is a 400.
- **Unique within the request.** Duplicates are a 400 — the whole point is unambiguous
  correlation, and two results sharing an id destroys that.
- Opaque to the backend. Not parsed, not interpreted, echoed verbatim.
- No length cap in V1, but note ids are reflected into responses and into Sentry events.

### Response

A `results` entry carries `id` **only** when its input supplied one. Entries never gain a
`null` or generated id — absent means absent, which is what lets a consumer tell the two
request shapes apart.

Every existing field keeps its current name, position and meaning.

### Validation ordering

Shape and id validation happen with the existing request checks, before colour validity. A
malformed list structure is reported ahead of a bad colour inside it, because the structure
has to be understood before its contents can be.

## Tech Stack

Inherits the repo: Python 3.13, Flask, pip, pytest, Ruff, mypy. No new dependency.

## Commands

```
Test:       python3 -m pytest
Typecheck:  python3 -m mypy
Lint:       python3 -m ruff check .
Format:     python3 -m ruff format --check .
Dev:        python3 -m src.app
```

## Project Structure

```
src/validation.py   gains shape and id validation
src/colors.py       carries the id through to each result
src/app.py          normalises the three request shapes before dispatch
tests/test_color_ids.py   NEW
```

## Testing Strategy

Route-level through the Flask test client, following the existing suite's conventions.

Required coverage:
- All three request shapes return 200, with the existing fields unchanged.
- An id supplied is echoed on the matching result; an id absent means no `id` key at all.
- Ids correlate correctly when the list order is **not** the natural one — post ids out of
  sequence and confirm each result carries the id of the colour it came from, not the id at
  its own position. This is the test that would catch a positional shortcut.
- Mixed strings and objects: 400.
- Duplicate ids: 400.
- Empty, whitespace-only and non-string ids: 400.
- An object entry missing `value`: 400.
- **No regression**: `tests/baseline_results_b44312e.json` still matches for requests that
  send no ids.

## Code Style

Match `src/validation.py` — guard clauses returning a message string, `None` meaning valid.
Annotate new public functions, per the existing mypy configuration.

## Boundaries

**Always**
- Run all four gates before committing. Baseline: 519 tests.
- Keep every existing response field byte-identical for requests that send no ids.

**Ask first**
- Any change to `error` or the existing error messages — that belongs to
  `backend-validation-reporting`.
- Generating ids server-side when a client supplies none.
- Changing how `backgroundColor` is supplied; it is a single value and gains no id.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Make ids required, or reject a request shape that works today.
- Use `Any`, `type: ignore`, or weaken a test to reach green.
- `git add -A` from the repo root.

## Success Criteria

1. All three request shapes return 200, with no change to existing fields.
2. A supplied id is echoed on the matching result; results for id-less requests have no `id`.
3. Ids correlate to their own colour, proven by an out-of-order test.
4. Mixed shapes, duplicate ids, non-string ids and objects missing `value` all return 400.
5. The stored baseline still matches for id-less requests.
6. All four gates pass.
7. Committed and pushed on a branch off `main`. No PR opened.

## Out of Scope (Deferred)

- Reporting every invalid entry — `backend-validation-reporting`.
- Format metadata — `backend-format-metadata`.
- Any id on `backgroundColor`.
- Server-generated ids.
