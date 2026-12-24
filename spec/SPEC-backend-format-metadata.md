# Spec: backend-format-metadata — V1

Module id: `backend-format-metadata` (see `capability-map-validation.md`)
Status: proposed
Depends on: nothing. Runs in parallel with `backend-color-ids`.

## Objective

Expose the supported colour formats as data, so a client can render a format selector
without hardcoding the list.

`jellyfish-frontend-web/src/api/colorFormat.ts` currently duplicates the nine members, their
display labels and an example each. That duplication was a deliberate, recorded decision
taken because no endpoint described them. This provides the endpoint.

**Success looks like:** `GET /api/formats/` returns every format with a label and a working
example.

## Behaviour

### The endpoint

`GET /api/formats/`, with `strict_slashes=False` to match the existing `/api/colors/`.

```json
{
  "formats": [
    {"name": "named", "label": "Named", "example": "red"},
    {"name": "hex", "label": "Hex", "example": "#ff0000"}
  ],
  "status": "success"
}
```

- **Order matches `COLOR_FORMATS`** so a client can render it directly without sorting.
- **`name`** is the exact `colorFormat` value to send. `rgba` is absent, as it is not a
  member.
- **`label`** is for display. The backend owns it so clients agree on capitalisation —
  `OKLCH`, not `Oklch`.
- **`example`** is a valid value for that format.

### Examples must be real

Every `example` must satisfy `is_valid_color` **and** `detect_format` back to its own
`name`. A test asserts this by executing them, not by inspection. An example that does not
validate is worse than no example — a client will put it in a placeholder and users will
copy it.

### What this cannot carry

Not validation rules. Since the malformed-function fix the backend validates by **attempting
the parse**, which is precisely why pattern matching was wrong. There is no regex or grammar
to export that would agree with the parser. `burgundy` is knowably invalid only by consulting
the name table or asking the API.

So this narrows client/server divergence but does not close it. Closing it is what
`backend-validation-reporting` does, by reporting failures precisely.

### Caching and cold starts

The payload is immutable for a given deploy. Set `Cache-Control` and an `ETag` so a client
can revalidate cheaply.

This endpoint is also the client's Render warm-up: a `GET` on mount wakes the service and
fetches something useful, replacing the bare ping on `origin/seer/fix/backend-cold-start`
@ `6021e7b`. It must therefore be cheap — no colour maths, no I/O, just the table.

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
src/parsers.py   gains the labels and examples beside COLOR_FORMATS
src/app.py       the new route
tests/test_format_metadata.py   NEW
```

Labels and examples belong next to `COLOR_FORMATS` in `src/parsers.py`, not in `src/app.py`.
That constant is already the single source of truth for format identity and the existing
invariant test guards it; splitting the metadata into the route layer would create a second
place to forget.

## Testing Strategy

Required coverage:
- `GET /api/formats/` returns 200 with all nine formats in `COLOR_FORMATS` order.
- `rgba` is absent.
- **Every example executes**: each validates and detects back to its own `name`, asserted by
  running them.
- Every format in `COLOR_FORMATS` has both a label and an example — so adding a tenth format
  without metadata fails a test. Derive from `COLOR_FORMATS`, not from a second literal list,
  or the assertion becomes a tautology.
- `/api/formats` without the trailing slash also works.
- The response carries caching headers.
- `/api/colors/` is untouched.

## Boundaries

**Always**
- Run all four gates. Baseline: 519 tests.
- Derive the format list from `COLOR_FORMATS`.

**Ask first**
- Adding anything beyond `name`, `label` and `example`.
- Any change to `/api/colors/`.
- Exporting a pattern or grammar — see above for why it cannot be made to agree.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Hardcode the format list separately from `COLOR_FORMATS`.
- Ship an example that does not validate.
- Use `Any`, `type: ignore`, or weaken a test to reach green.
- `git add -A` from the repo root.

## Success Criteria

1. `GET /api/formats/` returns all nine formats in `COLOR_FORMATS` order, `rgba` absent.
2. Every example validates and detects back to its own format, proven by execution.
3. A format lacking a label or example fails a test, with the list derived from
   `COLOR_FORMATS`.
4. Caching headers are set.
5. `/api/colors/` behaviour is unchanged, baseline included.
6. All four gates pass.
7. Committed and pushed. No PR opened.

## Out of Scope (Deferred)

- Exporting executable validation rules. Not achievable.
- Per-format syntax hints beyond one example.
- Localised labels.
- Any frontend change — `frontend-validation-ux`.
