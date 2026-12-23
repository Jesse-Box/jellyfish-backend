# Spec: backend-named-colors — V1

Module id: `backend-named-colors` (see `capability-map.md`)
Status: proposed
Depends on: `backend-hex-fix` (`../SPEC.md`) for the pytest baseline

## Objective

Accept CSS named colours — `red`, `rebeccapurple`, `cornflowerblue` — as input to
`POST /api/colors/`, for both `backgroundColor` and `foregroundColor`.

Today they are rejected. `detect_format` at `src/parsers.py:19-24` iterates `_PATTERNS` and
returns `None` when nothing matches, so `is_valid_color('red')` is `False`
(`src/parsers.py:27-28`) and `validate_request` returns
`Invalid backgroundColor format: red` with a 400 (`src/validation.py:45-46`).

**User:** anyone typing a colour the way CSS lets them type it. Named colours are the most
common spelling in hand-written CSS and the only supported CSS colour syntax the API
currently refuses.

**Success looks like:** `{"backgroundColor": "white", "foregroundColor": "red"}` returns 200
with a translucent `rgba()` result.

This module is a prerequisite for `backend-format-contract`, whose enum includes `named`.

## Tech Stack

Inherits `../SPEC.md` — Python 3.13, Flask 3.0.0, pip, pytest. **No new dependency.** The
name table is a hardcoded dict in a new `src/named_colors.py`, matching the repo's habit of
doing its colour maths by hand with only `math` and `re`.

## Commands

Inherits `../SPEC.md`:

```
Install:  python3 -m pip install -r requirements.txt
Test:     python3 -m pytest
Dev:      python3 -m src.app
```

## Project Structure

```
src/named_colors.py   NEW - NAMED_COLORS dict, name -> (r, g, b)
src/parsers.py        detect_format gains a named branch; parse_to_rgb and rgb_to_format gain one each
tests/test_named_colors.py   NEW - coverage for this module
```

## Code Style

Match `src/parsers.py` — aligned dict literals, section banner comments, early returns per
branch. The table is a flat literal, lowercase keys, 3-tuples:

```python
NAMED_COLORS = {
    "aliceblue":      (240, 248, 255),
    "antiquewhite":   (250, 235, 215),
    "aqua":           (0, 255, 255),
}
```

Detection is a set membership test, not a regex, because names are not regex-shaped:

```python
def detect_format(color):
    color = color.strip()
    if color.lower() in NAMED_COLORS:
        return "named"
    for fmt, pattern in _PATTERNS.items():
        if pattern.match(color):
            return fmt
    return None
```

## Behaviour

### Table contents

The full CSS Color Module Level 4 `<named-color>` set. Expected count is **148** — the 147
X11/SVG keywords plus `rebeccapurple` — but the implementer must verify that against the
CSS Color 4 named-colour table rather than trusting this spec, and encode the verified
number as a test assertion.

Excluded: `transparent` (it carries alpha, which the `(r, g, b)` table cannot express and
which would make the translucent search meaningless) and `currentColor` (a context-dependent
keyword, not a colour). Both must be rejected as invalid input, and a test must prove it.

### Matching

CSS colour keywords are ASCII case-insensitive, so `RED`, `Red` and `red` all resolve.
Keys are stored lowercase and lookups lowercase the input. `detect_format` already applies
`.strip()`, so surrounding whitespace is tolerated.

Names cannot collide with any existing pattern: every entry in `_PATTERNS`
(`src/parsers.py:6-16`) requires either a leading `#` or a `name(` function form, and every
named colour is bare alphabetic. Detection order is therefore not load-bearing, and the set
test goes first because it is O(1).

### Parsing

`parse_to_rgb` (`src/parsers.py:224`) gains a branch returning `NAMED_COLORS[color.lower()]`
directly. No conversion maths — the table is already sRGB 0-255.

### Output

`rgb_to_format` gains a `named` branch:

| Alpha | Returns |
|---|---|
| `a == 1` | the original name, echoed unchanged (`red` -> `red`) |
| `a < 1` | `rgba(r, g, b, a)` |

A named colour has no translucent spelling, so `rgba()` is the only honest output below full
opacity. Echoing the name at `a == 1` mirrors the existing hex branch, which returns
`#rrggbb` when `a == 1` and falls back to `rgba(...)` otherwise (`src/parsers.py:281-288`).

## Testing Strategy

Inherits the pytest setup from `../SPEC.md`; tests in `tests/test_named_colors.py`, driven
through the Flask test client.

Required cases:
- Table size equals the verified CSS Color 4 count.
- `red`, `white`, `rebeccapurple` and `cornflowerblue` each return 200 with well-formed
  `results`.
- `RED` and `Red` behave identically to `red`.
- `red` as `backgroundColor` works, not only as a foreground.
- A named colour in a multi-entry `foregroundColor` list works.
- `transparent` and `currentColor` return 400.
- A non-colour word (`banana`) returns 400 with the existing message shape.
- `detect_format` returns `"named"` for a name and is unchanged for all nine existing
  formats — assert a representative value per format still detects as before.
- Output: a case where `a < 1` returns an `rgba(...)` string, and a case where `a == 1`
  echoes the name.

No coverage threshold.

## Boundaries

**Always**
- Run `python3 -m pytest` before committing; all tests pass.
- Work on a feature branch created off `main`.
- Keep the table in its own module; do not inline 148 entries into `src/parsers.py`.

**Ask first**
- Any change to the nine existing `_PATTERNS` entries.
- Adding a dependency.
- Changing `rgb_to_format` branches other than the new `named` one.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Commit secrets. `src/app.py:9` already holds a hardcoded Sentry DSN — leave it as is.
- Commit `venv/` or `__pycache__/` contents, or `git add -A` from the repo root. Only
  `__pycache__/app.cpython-313.pyc` is tracked against `.gitignore:1-2`; `venv/` is not
  tracked at all.
- Weaken, skip, or delete a test to reach green.

## Success Criteria

1. `POST /api/colors/` with `{"backgroundColor": "white", "foregroundColor": "red"}` returns
   200 with a well-formed `results` array.
2. `detect_format('red')` returns `"named"`; `detect_format('RED')` likewise.
3. `src/named_colors.py` holds the full CSS Color 4 set, its size asserted by a test.
4. `transparent` and `currentColor` are rejected with 400.
5. A named colour resolving to `a < 1` returns `rgba(...)`; one resolving to `a == 1` echoes
   the name.
6. All nine pre-existing formats detect and respond exactly as before — no regression.
7. `python3 -m pytest` passes.
8. Work is on a feature branch off `main`, committed and pushed. No PR opened.

## Out of Scope (Deferred)

- `colorFormat` validation — that is `backend-format-contract`.
- Frontend support for named colours. `COLOR_FORMAT_RE` at
  `jellyfish-frontend-web/src/Form/index.jsx:6-7` rejects bare words, so names are
  unreachable from the UI until the stack revamp.
- Everything deferred by `../SPEC.md` — the bare `except Exception`, doc drift, open CORS,
  the hardcoded DSN, dead code, committed artefacts, CI.

## Resolved Decisions

- **`transparent` is rejected everywhere**, including as a `backgroundColor`. Operator
  decision. `find_best_rgba_match` assumes an opaque backdrop, so there is no coherent
  answer to give for a transparent one.
