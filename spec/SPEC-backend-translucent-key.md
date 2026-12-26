# Spec: backend-translucent-key — V1

Module id: `backend-translucent-key` (see `capability-map-translucent-key.md`)
Status: approved
Depends on: `backend-format-output`, which has **shipped** — `main` at `d6baa2b`
Amends: `SPEC-backend-format-contract.md:218-223`, whose reversibility argument this inverts

## Objective

Rename the response key `rgba` to `translucent`, and drop the old name.

**Success looks like:** a response reads `{"original": ..., "translucent": ..., "rgbaValues":
..., "id": ...}` and contains no key named `rgba`; every value is byte-identical to what the
same request produced before.

This is a rename. No value, no format, no behaviour changes.

## Why now

The key has been a misnomer since `fa888fc`. It holds `oklch(...)`, `lab(...)` and
`#rrggbbaa` strings for most formats, and since `backend-format-output` shipped it never holds
legacy `rgba(...)` for a computed result at all — the only `rgba(...)` a response can now carry
is a caller's own string echoed back by the already-translucent branch
(`src/colors.py:158-164`).

The operator gated this on `frontend-color-groups` having shipped. It shipped —
`jellyfish-frontend-web` `main` at `c573bb4` — so the gate is satisfied.

## Confirmed evidence

| Source | Fact |
|---|---|
| `src/colors.py:21-26` | `ColorResult` TypedDict declares `rgba: str` |
| `src/colors.py:162` | echo branch sets `"rgba": color` |
| `src/colors.py:171` | solver branch sets `"rgba": rgb_to_format(...)` |
| `src/app.py:74` | a docstring example response naming the key |
| `grep -c '["rgba"]' tests/*.py` | 25 references across six modules: `test_angle_units` 1, `test_color_ids` 1, `test_color_reading` 2, `test_format_output` 14, `test_formats` 3, `test_named_colors` 4 |
| `tests/baseline_results_b44312e.json` | 23 `"rgba":` entries |
| `.github/workflows/tests.yml:27-39` | four CI steps, in a job named `pytest` |
| `python3 -m pytest` on `main` | **887 passed** |

## Behaviour

### The key renames, nothing else

- `ColorResult` declares `translucent: str` in place of `rgba: str`
  (`src/colors.py:21-26`).
- Both construction sites set `translucent` — the echo branch at `:162` and the solver branch
  at `:171`.
- **No alias.** `rgba` does not appear as a response key anywhere, including alongside the new
  one.
- Key **order** in the dict stays as it is: `original`, then the renamed key, then
  `rgbaValues`, then `id` when present. Flask serialises in insertion order and the baseline
  fixture is compared as parsed JSON, so order is cosmetic — but gratuitous reordering makes
  the fixture diff unreadable.

### What must not change

**The CSS format alias `rgba()` is a different thing and stays exactly as it is.** These are
not the response key and must not be touched: `src/parsers.py:14` (`_PATTERNS`), `:87`
(`normalize_format`), `:518` (the shared `rgb`/`rgba` parse branch), `:573` (the unreachable
output branch). `rgba(...)` remains a valid value under `colorFormat: "rgb"`, and
`colorFormat: "rgba"` remains a 400.

Also unchanged: `rgbaValues` in name, shape and precision; every value the renamed key carries;
validation, error messages, status codes and the `id` echo.

## Tech Stack

Inherits the repo: Python 3.13, Flask, pytest, ruff, mypy. Virtualenv at `./venv`.
**No new dependency.**

## Commands

```
Run:        ./venv/bin/python -m src.app
Test:       ./venv/bin/python -m pytest
Lint:       ruff check .
Format:     ruff format --check .
Typecheck:  mypy
```

**Four gates, not three.** `.github/workflows/tests.yml:27-39` runs all four inside a job named
`pytest`, so a formatter failure is reported as "pytest failing" and reads like a broken test.
`ruff check` passing says nothing about formatting. `ruff` and `mypy` are **not** installed in
`./venv` — they resolve from pyenv shims on `PATH`, so run them bare; `python3 -m ruff` fails
with "No module named ruff".

## Project Structure

```
src/colors.py                         the TypedDict and both construction sites
src/app.py                            the docstring example
tests/*.py                            25 references across six modules
tests/baseline_results_b44312e.json   23 entries, regenerated
```

## Testing Strategy

pytest through the Flask test client, as the existing suite does.

Required coverage:

- **The key is `translucent`**: a successful response's result objects contain `translucent`
  and **no** `rgba` key. Assert the absence explicitly — a rename that leaves both keys present
  passes every value assertion and is exactly the failure mode an alias would introduce.
- **Values are byte-identical**: the regenerated baseline differs from the old one *only* in
  that key's name. Every `original`, `rgbaValues` and `id` is unchanged, and each entry's
  renamed value equals its old `rgba` value. Audit this programmatically, not by eye.
- **The format alias still works**: `colorFormat: "rgb"` with `rgba(255, 0, 0, 0.5)` still
  returns 200, and `colorFormat: "rgba"` still returns 400. This is the guard against a
  find-and-replace having reached `src/parsers.py`.
- **`rgbaValues` is untouched** in name, shape and precision.
- **The echo branch still echoes**: an already-translucent `rgba(...)` input comes back verbatim
  under the new key.

Baseline: **887 tests passing** on `main` at `d6baa2b`, verified by execution. The count must
not drop.

### Regenerating the baseline

Regenerate `tests/baseline_results_b44312e.json` as its own commit, separate from the source
change, so the diff is reviewable. It is loaded by **five** modules, not one —
`test_format_contract.py:13`, `test_color_ids.py:6`, `test_channel_attribution.py:7`,
`test_angle_units.py:9` and `test_malformed_color_functions.py:13` — with the wholesale
per-entry assertion at `test_format_contract.py:283-299`. All five fail together when the
shape changes.

## Code Style

Match the surrounding module. Full type annotations; `mypy` runs over `src`. No code comments —
rationale goes in the commit body.

## Boundaries

**Always**
- Run all four gates before committing, and confirm each actually ran.
- Work on a feature branch created off `main`.
- Check CI is green on the pull request, not merely green locally.

**Ask first**
- Renaming `rgbaValues`.
- Changing key order in the result dict.
- Any change to `src/parsers.py`.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request unless explicitly asked for that action.
- Emit both `translucent` and `rgba`. The operator chose a clean drop over an alias.
- Touch the `rgba()` **format** alias — `src/parsers.py:14`, `:87`, `:518`, `:573`.
- Run a blind find-and-replace of the string `rgba` across the repo.
- Change any value, only the key's name.
- Commit secrets. `src/app.py:9` holds a hardcoded Sentry DSN — leave it as is.
- Weaken, skip or delete a test to reach green.

## Success Criteria

1. Result objects carry `translucent` and no `rgba` key, asserted as an absence.
2. Every value is byte-identical to what the same request produced on `d6baa2b`.
3. `rgbaValues` is unchanged in name, shape and precision.
4. The `rgba()` format alias still parses, and `colorFormat: "rgba"` still returns 400.
5. The regenerated baseline differs only in the key's name, in its own commit.
6. All four gates pass, and CI is green on the PR. Test count 887 or higher.
7. Pushed to a feature branch.

## Out of Scope (Deferred)

- **`frontend-translucent-key`** — the consumer side, its own module and its own PR. The
  deploy window between them is accepted; see the capability map.
- **Renaming `rgbaValues`** — see the map's open questions.
- **The unreachable `rgba` output branch** at `src/parsers.py:573`, still deliberately in place.
