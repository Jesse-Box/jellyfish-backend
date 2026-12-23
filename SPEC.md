# Spec: Hex Format Regression Fix & Test Baseline — V1

## Objective

Fix the production `NameError` that makes every hex-format request return HTTP 500, and
establish the test baseline whose absence let that bug ship.

The defect is a single undefined name at `src/parsers.py:282`. The reason it warrants a
spec is the second half: this repository has no test runner, no test files, and no CI. A
crash on the happy path of the most common input format shipped on 2 December 2026 and was
found 21 days later by Sentry rather than by a test. Fixing the line without closing that
gap leaves the next identical bug equally free to ship.

**User:** consumers of the Jellyfish colour API — in practice `jellyfish-frontend-web`,
which sends hex as its primary format and has therefore been receiving a 500 on every
submit.

**Success looks like:** hex requests return 200 with a correct translucent colour, and a
test suite fails if any supported format regresses.

### Confirmed evidence

| Source | Fact |
|---|---|
| Sentry `JELLYFISH-BACKEND-36` | `NameError: name 'color' is not defined`, 9 events, 2 users, first seen 2026-12-02, last seen 2026-12-23, still firing |
| Sentry frames | `src/app.py:72` -> `src/colors.py:91` -> `src/parsers.py:282`, locals `fmt='hex'`, `original='#F7F7FF'` |
| Sentry release tag | All 9 events on `c239f658`, which is also local `HEAD` |
| `git log -L 282,282 -- src/parsers.py` | Line introduced by `c239f65` "Added: More color formats" |
| Operator validation | Non-hex input returns 200 — confirmed manually before this spec was written |
| `src/parsers.py:281` | The undefined name is the only one in `rgb_to_format`, and sits inside the `if fmt == "hex":` branch, so no other format can reach it |

## Tech Stack

- Python 3.13 (`.python-version`)
- Flask 3.0.0, Flask-CORS 4.0.0, sentry-sdk 2.35.0, gunicorn 23.0.0 (`requirements.txt`)
- Package manager: **pip**. `requirements.txt` is the only manifest — no lockfile, no
  `pyproject.toml`. Do not introduce Poetry, uv, or pipenv as part of this change.
- Test runner: **pytest**, added by this change. Neither pytest nor ruff is currently
  present in `venv/bin`.

## Commands

```
Install:  python3 -m pip install -r requirements.txt
Test:     python3 -m pytest
Test (v): python3 -m pytest -v
Dev:      python3 -m src.app          # serves 127.0.0.1:5000, debug=True
```

Ruff is configured only through `.vscode/settings.json:2-13` and is not installed, so there
is no lint command to run. Do not add one in this change.

## Project Structure

```
src/app.py          Flask app, Sentry init, the two routes
src/colors.py       Alpha/RGB search and per-colour result assembly
src/parsers.py      Format detection and colour-space conversion  <- the fix lands here
src/validation.py   Request-shape and colour-string validation
tests/              NEW - pytest suite
tests/conftest.py   NEW - Flask test client fixture
tests/test_formats.py  NEW - per-format regression coverage
requirements.txt    Pinned deps; gains pytest
```

## Code Style

Match the surrounding file. `src/parsers.py` uses aligned dict literals, section banner
comments, and early returns per format branch. Do not add explanatory comments to the
fixed line — the name change is self-describing.

The fix, in full:

```python
def rgb_to_format(r, g, b, a, fmt, original=None):
    alpha_str = f" / {a}"

    if fmt == "hex":
        original_len = len(original.replace("#", "")) if original else 6
```

Tests use plain pytest functions and the Flask test client, no classes:

```python
def test_hex_six_digit_returns_translucent_rgba(client):
    response = client.post(
        "/api/colors/",
        json={"backgroundColor": "#ffffff", "foregroundColor": "#ff0000"},
    )

    assert response.status_code == 200
    assert response.get_json()["results"][0]["original"] == "#ff0000"
```

## Testing Strategy

Framework pytest, tests in `tests/`, exercised through the Flask test client so each case
covers the real route, validation, search, and formatting path end to end. No unit tests
below the route level in this version.

**Per-format coverage.** `src/parsers.py:6-16` registers nine format keys — `hex`, `rgba`,
`rgb`, `hsl`, `hwb`, `oklch`, `oklab`, `lch`, `lab`. One passing case per key, plus the
four hex length variants (3, 4, 6, 8 digits), parametrised over a single test body.

For every case assert:
- status is 200
- `results[0]["original"]` echoes the submitted string exactly
- `results[0]["rgbaValues"]` has integer `r`, `g`, `b` in 0-255 and numeric `a` in 0-1
- `results[0]["rgba"]` is a non-empty string

**Exact numeric pinning.** Structural assertions above cover every format; in addition, pin
`rgbaValues` numerically for a small set of known cases — at minimum pure red on white and
one mid-tone — asserting exact `r`, `g`, `b` and `a`. Output *strings* stay structural. The
colour maths is the part that can be silently wrong; alpha comes from a 100-step float sweep
at `src/colors.py:8-62`, so pinning string formatting would turn any rounding or step-count
change into a rewrite of every test even when the maths is correct.

**Hex branch assertions.** The bug lived in the hex branch, so pin its actual behaviour
rather than assuming format round-trips. Verified by reading `src/parsers.py:281-288`:

| Input | Alpha | Returned `rgba` field |
|---|---|---|
| 6-digit hex | `< 1` | `rgba(r, g, b, a)` — **not** hex |
| 6-digit hex | `== 1` | `#rrggbb` |
| 4- or 8-digit hex | any | `#rrggbbaa` |

A test asserting "hex in, hex out" would be wrong for the common case and must not be
written.

**Regression guard.** At least one test must fail against the current `HEAD` for the
documented reason (`NameError`), and pass after the fix. Confirm that ordering explicitly
rather than writing the fix first.

**Also cover:** `foregroundColor` as a list as well as a scalar — `src/app.py:72` passes the
raw `foreground_color` to `calculate_transparent_colors`, not the normalised
`foreground_list` built at `src/app.py:57-62`, so the two paths differ and both are reachable.

No coverage threshold in V1. The suite's job is to catch format regressions, not to hit a
percentage.

## Boundaries

**Always**
- Run `python3 -m pytest` before committing; all tests pass.
- Work on a feature branch created off `main`.
- Pin `pytest` with an explicit version in `requirements.txt`, matching the existing style.
- Confirm the new test fails pre-fix and passes post-fix.

**Ask first**
- Any change to `src/parsers.py` beyond line 282.
- Adding a dependency other than pytest.
- Touching `README.md` or `API_USAGE_EXAMPLES.md`.

**Never**
- Push `main`, or force-push any branch with an open PR.
- Open, merge, or close a pull request.
- Commit secrets. Note `src/app.py:9` already contains a hardcoded Sentry DSN — leave it
  exactly as is; rotating it is out of scope and not a decision for this change.
- Commit `venv/` or `__pycache__/` contents, or `git add -A` from the repo root. Exactly
  one artefact is tracked against `.gitignore:1-2` — `__pycache__/app.cpython-313.pyc`;
  `venv/` is not tracked at all, though it exists on disk. Do not add to either, and do not
  remove the tracked file here.
- Weaken, skip, or delete a test to reach green.

## Success Criteria

1. `src/parsers.py:282` reads `original.replace("#", "")`; `color` appears nowhere in
   `rgb_to_format`.
2. `POST /api/colors/` with `{"backgroundColor": "#ffffff", "foregroundColor": "#ff0000"}`
   returns 200 with a well-formed `results` array.
3. `python3 -m pytest` passes, covering all nine format keys and the four hex length
   variants.
4. At least one new test fails on `c239f65` with `NameError: name 'color' is not defined`
   and passes after the fix.
5. `pytest` is pinned in `requirements.txt`.
6. Both scalar and list `foregroundColor` are covered.
7. No behaviour change for non-hex formats — their responses are byte-identical before and
   after the fix.
8. Work is on a feature branch off `main`, committed and pushed. No PR opened.

## Out of Scope (Deferred)

- **Bare `except Exception` at `src/app.py:82-86`** — echoes the raw Python exception string
  to clients, which is how `name 'color' is not defined` reached the HTTP response body. A
  real information leak, deliberately separated to keep this change reviewable.
- **Doc drift** — `README.md` and `API_USAGE_EXAMPLES.md` document a response field
  `originalHex`, but `src/colors.py:90` returns `original`; `API_USAGE_EXAMPLES.md:160-167`
  advertises a `GET /api/data/colors/` route that is not registered; the README's supported
  formats table lists hex only.
- **Wide-open CORS** — `CORS(jellyfish)` at `src/app.py:19` has no origin allowlist,
  contradicting the README's "CORS Protection" claim.
- **Hardcoded Sentry DSN and `send_default_pii=True`** at `src/app.py:9-12`, with 100%
  trace and profile sampling.
- **Dead code** — `is_valid_hex` and `normalize_hex` (`src/validation.py:4,20`) have no
  callers.
- **One tracked build artefact** — `__pycache__/app.cpython-313.pyc`, committed against
  `.gitignore:1-2`. `venv/` is present on disk but untracked.
- **CI** — no `.github/` exists. A workflow running this suite on push is the natural
  follow-up, and the reason the suite is worth having.

## Resolved Decisions

- **Test strictness:** structural assertions on output strings, exact numeric assertions on
  `rgbaValues` for a few known cases. Operator decision.
- **8-digit hex at full opacity returns `#rrggbbff`, and that is intended.** The
  `original_len in (4, 8)` branch at `src/parsers.py:283` deliberately precedes the `a == 1`
  check, so an input carrying an alpha channel yields output carrying one. Consistent with
  the documented purpose of the `original` parameter (`src/parsers.py:277`) — preserving
  input notation — and `#rrggbbff` is valid CSS. The suite pins this as expected behaviour
  rather than flagging it.
- **Documentation is not a source of truth in this repo.** Derive behaviour from the
  implementation; `README.md` and `API_USAGE_EXAMPLES.md` are known-drifted.
