# Spec: backend-format-contract — V1

Module id: `backend-format-contract` (see `capability-map.md`)
Status: proposed
Depends on: `backend-named-colors` (enum member `named`), `backend-hex-fix` (`../SPEC.md`)

## Objective

Require a `colorFormat` field on `POST /api/colors/` and validate it against every colour
string in the request, rejecting mismatches with a 400.

Today the API infers each colour's format independently — `parse_to_rgb(background_color)`
at `src/colors.py:77` and `detect_format(color)` per iteration at `src/colors.py:85`. A
request may silently mix formats. After this change the caller declares one format and the
API holds them to it.

**User:** the API's callers, and the forthcoming frontend format selector. Declaring the
format turns a class of silent misreads into an explicit error — a value the caller believes
is one format but which detection reads as another currently produces a plausible-looking
wrong answer rather than a complaint.

**Success looks like:** `{"colorFormat": "hex", "backgroundColor": "#fff",
"foregroundColor": "rgb(255,0,0)"}` returns 400 naming the offending field.

### Breaking change, accepted

`colorFormat` is required, so every request without it returns 400. The deployed frontend
sends no such field (`jellyfish-frontend-web/src/App.jsx:34-40`), so it stops working the
moment this ships. The operator has accepted this: it is a hobby project, deploy ordering is
explicitly not a concern, and the frontend is being rebuilt. Recorded here so the breakage
is a decision on the record rather than a surprise.

## Tech Stack

Inherits `../SPEC.md`. No new dependency.

## Commands

```
Install:  python3 -m pip install -r requirements.txt
Test:     python3 -m pytest
Dev:      python3 -m src.app
```

## Project Structure

```
src/parsers.py        gains COLOR_FORMATS and normalize_format
src/validation.py     gains colorFormat presence, membership and match checks
src/app.py            passes colorFormat into validate_foreground_list
tests/test_format_contract.py   NEW
```

## Behaviour

### The enum

A single tuple in `src/parsers.py`, the one source of truth, ordered as the contract states:

```python
COLOR_FORMATS = ("named", "hex", "rgb", "hsl", "hwb", "lab", "lch", "oklab", "oklch")
```

`rgba` is **not** a member. `src/validation.py` imports this rather than restating it.

### Aliasing

`detect_format` can return `"rgba"` (`src/parsers.py:8`), which is not an enum member, so
comparisons go through an alias helper in `src/parsers.py` beside `detect_format`:

```python
def normalize_format(fmt):
    return "rgb" if fmt == "rgba" else fmt
```

`rgb()` and `rgba()` already share one parse branch at `src/parsers.py:242`, so this adds no
maths. Output spelling is untouched — `rgb_to_format` still emits `rgba(...)` strings, which
is what a translucent result must be spelled as.

### Assertion, not instruction

The declared format is checked against the value and then discarded. `detect_format`
continues to drive `parse_to_rgb`, and no result changes for a request that validates. A
caller cannot use `colorFormat` to force a string to parse as something detection disagrees
with.

### Validation order

Deterministic, so error messages are testable. The first failure wins:

1. Content-Type is not JSON — existing, `src/validation.py:28-29`
2. No JSON body — existing, `src/validation.py:33-34`
3. `backgroundColor` missing — existing, `src/validation.py:39-40`
4. `foregroundColor` missing — existing, `src/validation.py:42-43`
5. `colorFormat` missing — **new**
6. `colorFormat` not in `COLOR_FORMATS` — **new**
7. `backgroundColor` is not a valid colour — existing, `src/validation.py:45-46`
8. `backgroundColor`'s detected format does not match — **new**
9. `foregroundColor[i]` is not a valid colour — existing, `src/validation.py:49-52`
10. `foregroundColor[i]`'s detected format does not match — **new**

Steps 9 and 10 run per entry in index order, so the lowest failing index is reported.
`validate_foreground_list` takes a second parameter, `color_format`; `src/app.py:63` updates
to pass it.

### Error messages

All return 400 with the existing body shape, `{"error": <msg>, "status": "error"}`.

| Condition | Message |
|---|---|
| Missing | `colorFormat is required` |
| Not a member | `Invalid colorFormat: {value}. Expected one of: named, hex, rgb, hsl, hwb, lab, lch, oklab, oklch` |
| Background mismatch | `backgroundColor does not match colorFormat '{fmt}': {value}` |
| Foreground mismatch | `foregroundColor at index {i} does not match colorFormat '{fmt}': {value}` |

The membership message enumerates the allowed values, unlike the terser existing messages.
This is a deliberate deviation — an enum rejection that does not name the enum forces the
caller to go read the source. The allowed list must be derived from `COLOR_FORMATS` at
runtime, not typed out a second time.

## Code Style

Match `src/validation.py` — guard clauses returning a message string, `None` meaning valid:

```python
def validate_request(request):
    ...
    color_format = data.get("colorFormat")

    if not color_format:
        return "colorFormat is required"

    if color_format not in COLOR_FORMATS:
        expected = ", ".join(COLOR_FORMATS)
        return f"Invalid colorFormat: {color_format}. Expected one of: {expected}"
```

## Testing Strategy

Inherits the pytest setup from `../SPEC.md`; tests in `tests/test_format_contract.py` via
the Flask test client.

Required cases:
- Missing `colorFormat` returns 400 with the exact message.
- `colorFormat: "rgba"` returns 400 — it is not a member, and this is the one rejection a
  caller is most likely to be surprised by.
- An unknown string (`"cmyk"`) returns 400, and the message names all nine members.
- Each of the nine members accepts a representative value and returns 200.
- `colorFormat: "rgb"` with `rgba(255, 0, 0, 0.5)` returns 200 — the alias.
- `colorFormat: "hex"` with `rgb(255, 0, 0)` returns 400 naming `backgroundColor`.
- `colorFormat: "named"` with `#ff0000` returns 400.
- A mismatch at foreground index 1 of 3 reports index 1.
- A background mismatch wins over a simultaneous foreground mismatch.
- Both scalar and list `foregroundColor` are validated.
- **Invariant:** every value `detect_format` can return, passed through `normalize_format`,
  is in `COLOR_FORMATS`, and every member of `COLOR_FORMATS` is reachable from some input.
  This is the test that catches a tenth format being added to `_PATTERNS` without the enum
  being updated.
- **No regression:** for a request that validates, `results` is byte-identical to the
  response the same request produced before this change.

## Boundaries

**Always**
- Run `python3 -m pytest` before committing; all tests pass.
- Work on a feature branch created off `main`.
- Derive the allowed-values message from `COLOR_FORMATS`, never a second literal.

**Ask first**
- Changing any of the nine existing `_PATTERNS` entries.
- Changing `rgb_to_format` output spellings.
- Altering steps 1-4, 7 or 9 of the validation order, or their existing messages.
- Adding a dependency.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Use `colorFormat` to select a parse path — it is an assertion only.
- Commit secrets. `src/app.py:9` already holds a hardcoded Sentry DSN — leave it as is.
- Commit `venv/` or `__pycache__/` contents, or `git add -A` from the repo root.
- Weaken, skip, or delete a test to reach green.

## Success Criteria

1. A request without `colorFormat` returns 400 with `colorFormat is required`.
2. `colorFormat` outside `COLOR_FORMATS` returns 400 with a message naming all nine members,
   derived from the tuple.
3. `rgba` is rejected as a `colorFormat` value, while `rgba(...)` is accepted as a value
   under `colorFormat: "rgb"`.
4. A declared format not matching `backgroundColor` returns 400 naming that field.
5. A declared format not matching `foregroundColor[i]` returns 400 naming index `i`, lowest
   index first.
6. All nine members accept a representative value and return 200.
7. For any request that validates, `results` is unchanged from pre-change behaviour.
8. The invariant test relating `detect_format` outputs to `COLOR_FORMATS` passes.
9. `python3 -m pytest` passes.
10. Work is on a feature branch off `main`, committed and pushed. No PR opened.

## Out of Scope (Deferred)

- The frontend selector — `frontend-format-selector`, folded into the stack revamp.
- Per-colour formats. One `colorFormat` governs the whole request, which removes the
  format-mixing that works today; a future version could accept a per-colour structure.
- Accepting `colorFormat` as optional with a detection fallback. Considered and rejected:
  the operator chose a required field.
- Everything deferred by `../SPEC.md` — the bare `except Exception` (which will now also
  wrap these validation paths), doc drift, open CORS, the hardcoded DSN, dead code,
  committed artefacts, CI.

## Resolved Decisions

- **Documentation is not a source of truth in this repo.** `README.md` and
  `API_USAGE_EXAMPLES.md` are already drifted from the code and are not to be consulted when
  deriving behaviour. Read the implementation. This change makes them wrong in a new way — a
  required field they do not mention — and that is accepted, not queued as work.

- **The response does not echo `colorFormat`.** Operator decision. The field is a pure echo
  carrying no information the caller lacks, and it is derivable from `results[i].original`
  via `detect_format`. Decisive factor: adding a response field later is additive and
  non-breaking, while removing one is breaking, so not echoing is the reversible choice.
  The precedent is also weaker than it looks — `jellyfish-frontend-web/src/Results/index.jsx:26`
  reads `response.backgroundColor || backgroundColor`, so even the echo that does exist is
  convenience rather than contract.
