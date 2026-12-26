# Spec: backend-format-output — V1

Module id: `backend-format-output` (see `capability-map-format-output.md`)
Status: approved
Depends on: nothing. First in the build order.
Amends: `SPEC-backend-format-contract.md:76-78` and its Ask-first entry at `:172`;
`SPEC-backend-named-colors.md:109-116` and its Success Criterion at `:167`

## Objective

Make the declared `colorFormat` govern the response's output spelling, for every format that
can physically express alpha.

**Success looks like:** `colorFormat: "hex"` with `#dcdcdc` returns `#fdfdfdde`, not
`rgba(253, 253, 253, 0.87)`; one declared format produces exactly one output spelling; and no
computed result is spelled in legacy comma syntax.

This is a gap-closing change, not a new capability. Seven of the nine formats already work.

## Confirmed evidence

Every row verified by execution or by reading the implementation, not from the README — which
this repo already treats as drifted (`SPEC-backend-format-contract.md:212-216`).

| Source | Fact |
|---|---|
| `rgb_to_format` run directly | `oklch`, `lab`, `lch`, `hsl`, `hwb`, `oklab` and `rgb` already return format-native strings |
| `rgb_to_format` run directly | `hex` in `#dcdcdcff` -> `#fdfdfdde`; `hex` in `#dcdcdc` -> `rgba(253, 253, 253, 0.87)` |
| `rgb_to_format` run directly | `rgb(255 0 0)` -> `rgb(255 0 0 / 1)` but `rgba(255, 0, 0, 1)` -> `rgba(255, 0, 0, 1)`, both under `colorFormat: "rgb"` |
| `src/colors.py:163` | The only call site of `rgb_to_format` in the codebase |
| `src/colors.py:160` | Passes bare `detect_format(color)`, never `normalize_format` — the source of the two-spelling leak |
| `src/colors.py:150-156` | The `alpha < 1` branch returns `"rgba": color`, echoing the input; it never reaches `rgb_to_format` |
| `src/validation.py:131` | Rejects any value whose detected format differs from the declared one, so `detect_format(color) == colorFormat` downstream |
| `src/parsers.py:566-573` | The `hex` branch: `#rrggbbaa` for 4/8-digit input, `#rrggbb` when opaque, `rgba(...)` otherwise |
| `src/parsers.py:86-87` | `normalize_format` maps `"rgba"` -> `"rgb"` and is otherwise identity |
| Computed over all 2-dp alphas | Worst-case `round(a * 255) / 255` error is **0.001961**, at `a = 0.1` |
| `python3 -m pytest` on `main` | **849 passed** |
| `ruff check .` / `mypy` on `main` | Both clean; resolved from pyenv shims, not the venv |

## What is wrong today

**3-digit and 6-digit `hex` abandon the declared format for no physical reason.** The branch at
`src/parsers.py:566-573` already emits `#rrggbbaa` when the caller typed 4 or 8 digits. A
caller who typed `#dcdcdc` gets `rgba(253, 253, 253, 0.87)` instead, even though `#fdfdfdde` is
valid CSS and the code is already capable of producing it. The declared format round-trips only
if the caller happened to guess the right digit count. This is the module's main defect.

**One declared format produces two output spellings.** `src/colors.py:160` calls bare
`detect_format`, so `rgba(255, 0, 0, 1)` reaches the `fmt == "rgba"` branch
(`src/parsers.py:575-576`) and returns legacy comma syntax, while `rgb(255 0 0)` under the
*same* declared `colorFormat: "rgb"` returns slash syntax. `normalize_format` exists at
`src/parsers.py:86-87` precisely to collapse this and is simply not applied here.

**`named` cannot round-trip, and that is physics.** A CSS keyword is a fixed sRGB triple with
no alpha channel. Recorded as a limitation, not fixed — see *Resolved Decisions*.

## Behaviour

### `hex` always returns hex

The `hex` branch returns a hex string in every case:

| Case | Output |
|---|---|
| Result is opaque (`a == 1`) | `#rrggbb` — unchanged from today |
| Input was 4 or 8 digits | `#rrggbbaa` — unchanged from today |
| **Input was 3 or 6 digits and `a < 1`** | **`#rrggbbaa`** — was `rgba(...)` |

The `rgba(...)` fallback leaves the `hex` branch entirely.

**This accepts an alpha quantisation for 3/6-digit input that it did not previously carry.**
`round(a * 255)` is lossy against the 2-dp alphas the solver emits — worst case **0.001961**,
computed across every 2-dp value. 4/8-digit input already pays this
(`src/parsers.py:569`), so the change extends an existing cost rather than introducing a new
kind. `rgbaValues` continues to carry the unquantised alpha, so no precision is lost from the
response as a whole.

The digit-count preservation for 4/8-digit input stays. `original` keeps being read for that
decision only (`src/parsers.py:567`).

### One spelling per declared format

`src/colors.py:160` applies `normalize_format` to the detected format before handing it to
`rgb_to_format`, so `colorFormat: "rgb"` produces `rgb(r g b / a)` whether the caller wrote
`rgb()` or `rgba()`.

The `fmt == "rgba"` branch at `src/parsers.py:575-576` becomes unreachable from the response
path. **Leave the branch in place** — `rgb_to_format` is a public-ish function with a
`ValueError` default, and deleting a branch is a separate concern from not routing to it. Note
its unreachability in the commit body.

### `named` falls back in modern syntax

`named` still cannot round-trip — a CSS keyword has no alpha channel, and that does not change.
What changes is **how the fallback is spelled**.

| Case | Output |
|---|---|
| Result is opaque (`a == 1`) | the keyword, echoed — unchanged from today |
| **Result is translucent (`a < 1`)** | **`rgb(r g b / a)`** — was `rgba(r, g, b, a)` |

`alpha_str` is already built at `src/parsers.py:559` and used verbatim by seven other branches,
so this is a one-line swap at `:564` onto machinery that already exists.

**Why, per MDN's `rgb()` reference**, which is the authority the operator named:

> "The `rgba()` functional notation is an alias for `rgb()`. They are exactly equivalent. It is
> recommended to use `rgb()`."

MDN files the comma form under a heading reading "Legacy syntax: comma-separated values", and
records the slash-alpha form as Baseline — widely available since July 2015. There is no
compatibility argument for the legacy spelling here: the frontend already renders
`rgb(r g b / a)` from the `rgb` branch today.

After this change **no branch of `rgb_to_format` reachable from the response emits legacy comma
syntax.** The one remaining `rgba(...)` producer, `src/parsers.py:575-576`, is unreachable once
`normalize_format` is applied (see *One spelling per declared format*).

This revises an operator decision taken earlier in the same initiative, which was to keep
`rgba(...)` for `named` and document it. The reversal is on better information: the earlier
choice was framed as "keep the status quo and change no test", and the legacy-versus-modern
distinction was not weighed. `named`'s inability to round-trip is unchanged — only its spelling
is modernised.

### The already-translucent branch is unchanged

`src/colors.py:150-156` returns the caller's own string when `alpha < 1`. It is already in the
declared format and has nothing to convert. Do not route it through `rgb_to_format` "for
consistency" — that would replace the caller's exact input with a re-derived approximation.

**This is the one exception to the no-legacy-syntax rule, and it is deliberate.** A caller who
sends `rgba(255, 0, 0, 0.5)` gets `rgba(255, 0, 0, 0.5)` back, because that is their own string.
The rule is therefore scoped to *computed* results, not echoes. Any test asserting the rule must
be scoped the same way or it will fail on this branch.

### What must keep working

- Every format other than `hex` returns byte-identical output to today.
- Opaque `hex` still returns `#rrggbb`; 4/8-digit `hex` still returns `#rrggbbaa`.
- `rgbaValues` is untouched in shape and precision for every format.
- Validation, error messages, status codes and the `id` echo are untouched.
- `colorFormat` remains an assertion checked against the value, never a parse instruction
  (`SPEC-backend-format-contract.md` frozen contract).

## Tech Stack

Inherits the repo: Python 3.13, Flask, pytest, ruff, mypy. Virtualenv at `./venv`.
**No new dependency.**

## Commands

```
Run:        ./venv/bin/python -m src.app    # serves http://127.0.0.1:5000
Test:       ./venv/bin/python -m pytest
Lint:       ruff check .
Format:     ruff format --check .
Typecheck:  mypy
```

**There are four gates, not three — `ruff check` and `ruff format` are different commands.**
`.github/workflows/tests.yml:27-39` runs `pytest`, `ruff check .`, `ruff format --check .` and
`mypy`, all inside a job *named* `pytest`, so a formatter failure reports as "pytest failing"
and reads like a test failure. Lint passing says nothing about formatting. Run
`ruff format .` to fix, `ruff format --check .` to verify.

**The venv is partially provisioned — verified, not assumed.** `pytest` is installed inside
`./venv`, but `ruff` and `mypy` are **not**, despite both being pinned in `requirements.txt`.
They resolve instead from pyenv shims on `PATH`, at exactly the pinned versions (`ruff 0.17.8`,
`mypy 1.18.2`), and both pass clean on `main`. So lint and typecheck are run bare, not as
`python3 -m`, which fails with "No module named ruff".

If a later environment lacks the shims, `./venv/bin/python -m pip install -r requirements.txt`
provisions them into the venv and the `python3 -m` spellings start working. Do not "fix" this
by editing `requirements.txt`.

## Project Structure

```
src/parsers.py                        the hex branch at :566-573
src/colors.py                         normalize_format applied at :160
tests/test_format_output.py           NEW
tests/test_formats.py                 hex expectations updated
tests/test_named_colors.py            the translucent-fallback assertion and its test name
tests/baseline_results_b44312e.json   regenerated, reviewed as a diff
```

## Testing Strategy

pytest, driving the Flask test client through `tests/conftest.py` as the existing suite does.

Required coverage:

- **Every format returns its own spelling.** One parametrised test over all nine declared
  formats asserting the response's `rgba` value starts with that format's function name — or
  `#` for hex — with `named` as the one documented exception. This is the test that states the
  module's whole point.
- **`hex` round-trips at every digit count**: 3, 4, 6 and 8 digits all return a `#`-prefixed
  string when the result is translucent, and `#rrggbb` when opaque.
- **The `#dcdcdc` case specifically**, since it is the defect: asserts `#fdfdfdde` rather than
  `rgba(...)`.
- **Alpha quantisation is bounded**: for a translucent 6-digit hex result, the alpha recovered
  from the last two digits is within 0.002 of `rgbaValues["a"]`. Assert the bound, not a magic
  literal.
- **One spelling per declared format**: `colorFormat: "rgb"` with `rgb(255 0 0)` and with
  `rgba(255, 0, 0, 1)` return the *same* spelling as each other.
- **`named` returns `rgb(r g b / a)` when translucent** and the echoed keyword when opaque.
  `tests/test_named_colors.py:146-156` changes, and so does its name — it currently reads
  `test_translucent_named_color_returns_rgba`, which becomes false. Rename it rather than
  leaving a test whose name contradicts its assertion.
- **No computed result uses legacy comma syntax.** Drive every one of the nine formats through a
  translucent request and assert no response value matches `rgba(`. Scope the test to the solver
  path — the already-translucent echo branch legitimately returns a caller's own `rgba(...)`
  string and must be excluded, not "fixed".
- **Untouched formats are byte-identical**: the regenerated baseline differs from the old one
  *only* in hex, `named`-translucent and `rgba()`-input entries. Assert this as a property of
  the diff during review; it is the cheapest proof the change is as narrow as claimed.
- **`rgbaValues` is unchanged** for a 6-digit hex request — the quantisation lives in the
  string only.

Baseline: **849 tests passing** — verified by running `python3 -m pytest` on `main`. The module
must not reduce that count.

### Regenerating the baseline

`tests/baseline_results_b44312e.json` is asserted wholesale at
`tests/test_format_contract.py:283-299`. Regenerate it as its own commit, separate from the
behaviour change, so the diff is reviewable. Every changed entry must be a hex case, a translucent
`named` case, or an `rgba()`-input case; a changed entry anywhere else means the change leaked.

## Code Style

Match the surrounding module. Type annotations on everything; `mypy` runs over `src`. No code
comments — naming carries the meaning, and the reasoning goes in the commit body. Where a
comment already sits at an edited site, keep one there but make it describe present behaviour.

## Boundaries

**Always**
- Run all **four** gates before committing — pytest, `ruff check .`, `ruff format --check .`
  and `mypy`. Baseline: 849 tests, lint clean, format clean, `mypy` reporting "no issues found
  in 6 source files".
- Check all four actually ran. `python3 -m ruff` exits non-zero with "No module named ruff" in
  this venv, which is easy to mistake for a lint failure or to skip past.
- Never infer formatting from lint. `ruff check` passes on code `ruff format` would rewrite,
  and the CI job's name hides which step failed.
- Work on a feature branch created off `main`.
- Keep `rgbaValues` exact; quantisation belongs to the hex string alone.
- Spell every computed alpha with the shared `alpha_str` at `src/parsers.py:559`, never a
  hand-written comma form.

**Ask first**
- Touching any `rgb_to_format` branch other than `hex` and `named`.
- Deleting the now-unreachable `rgba` branch at `src/parsers.py:575-576`.
- Consolidating the nine inline precision f-strings.
- Changing the unconditional `/ 1` on opaque results.
- Adding a dependency.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Rename the `rgba` response key, or add a `translucent` alias — that is
  `backend-translucent-key`, deferred until `frontend-color-groups` has shipped.
- Touch `jellyfish-frontend-web`. Another agent is writing there on `feat/color-groups`.
- Route the `alpha < 1` branch (`src/colors.py:150-156`) through `rgb_to_format`.
- Use `colorFormat` to select a parse path — it stays an assertion.
- Commit secrets. `src/app.py:9` already holds a hardcoded Sentry DSN — leave it as is.
- Weaken, skip or delete a test to reach green.

## Success Criteria

1. `colorFormat: "hex"` with `#dcdcdc` returns `#fdfdfdde`.
2. `hex` returns a `#`-prefixed string for 3, 4, 6 and 8 digit input, translucent or opaque.
3. `colorFormat: "rgb"` returns one spelling whether the value was written `rgb()` or `rgba()`.
4. Every format except `named` returns its own spelling, asserted as a parametrised test over
   all nine.
5. `named` returns `rgb(r g b / a)` when translucent and the echoed keyword when opaque; its
   inability to round-trip is documented, not papered over.
6. No computed result anywhere in the response uses legacy comma syntax, asserted across all
   nine formats, with the already-translucent echo branch explicitly excluded.
7. The `alpha < 1` echo branch is unchanged.
8. `rgbaValues` is unchanged in shape and precision for every format.
9. The regenerated baseline differs only in hex, `named`-translucent and `rgba()`-input
   entries, committed separately from the behaviour change.
10. All four gates pass — pytest, `ruff check`, `ruff format --check` and `mypy`. Test count
    is 849 or higher, and CI is green on the pull request rather than merely green locally.
11. Committed and pushed to a feature branch. No PR opened.

## Out of Scope (Deferred)

- **`backend-translucent-key`** — renaming `rgba` to `translucent`. Operator decision to
  sequence it after `frontend-color-groups` ships. See the capability map.
- **A shared precision helper**, **echoing `colorFormat`**, **repurposing `rgbaValues`**, and
  **the unconditional `/ 1`** — all recorded in the capability map's Deferred section.
- **Promising the caller their own numbers.** Out of reach by construction; see the map.

## Resolved Decisions

- **`named` falls back to `rgb(r g b / a)`, not `rgba(r, g, b, a)`.** Revised operator
  decision. The first pass kept the legacy comma form on the grounds that it changed no test;
  the operator then raised MDN's `rgb()` reference, which states that "`rgba()` ... is an alias
  for `rgb()` ... It is recommended to use `rgb()`" and files the comma form under "Legacy
  syntax". Consistency with the seven branches that already use `alpha_str` settles it. The
  rejected third option, `color-mix(in srgb, gainsboro 87%, transparent)`, remains rejected: it
  is the only spelling that truly keeps the keyword, but it introduces a wholly new output shape
  for one format's sake. `named` is still documented as the one format that cannot round-trip.
  This amends `SPEC-backend-named-colors.md:109-116`, whose reasoning — "`rgba()` is the only
  honest output below full opacity" — was right that the keyword must be abandoned and wrong
  only about which spelling to abandon it to.

- **This spec amends `SPEC-backend-format-contract.md:76-78`**, which asserted that a
  translucent result "must be spelled as `rgba(...)`". That is true only for `named`. The
  amendment is recorded here rather than by editing that spec, per this repo's convention that
  a shipped spec describes what existed when it shipped.

- **The byte-identical criteria at `SPEC-backend-format-contract.md:160-161` and `:195` are
  retired** for hex and `rgba()`-input cases, and restated in this module's Success Criterion
  8 as "differs only in the intended entries".

## Open Questions

1. **Does the frontend render `#rrggbbaa` correctly in the swatch?**
   `jellyfish-frontend-web/src/SwatchPair/swatch.tsx:17` puts the string into
   `style={{ backgroundColor }}`, and React silently drops an invalid inline style. 8-digit hex
   is well supported, so this is expected to pass — but it is worth one manual check, and it
   cannot be tested from this repo.
