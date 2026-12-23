# Spec: backend-search-accuracy — V1

Module id: `backend-search-accuracy`
Status: proposed
Not part of the Explicit Colour Format initiative — see `capability-map.md` for that.
Depends on: `backend-hex-fix` (`../SPEC.md`) for the pytest suite this modifies.
Branch from `fix/hex-format-nameerror`, which is not yet merged.

## Objective

Make the translucent match actually reproduce the colour it was asked for.

`find_best_rgba_match` solves the blend equation exactly at `src/colors.py:20`, then
discards that precision: `src/colors.py:24-26` rounds each channel to the nearest multiple
of 8 and clamps to `[0, 248]`, and `src/colors.py:29-35` tests a neighbourhood at +/-8. Every
candidate the search can return is therefore a multiple of 8 no greater than 248.

**User:** anyone relying on the result being the colour they asked for. For an app whose
purpose is perceptual equivalence, returning a different colour is the one failure that
matters.

**Success looks like:** every returned `rgbaValues` blends back onto the background to the
exact target.

### Measured current behaviour

Across 400 pseudo-random colours against a white background:

| | Inexact results | Worst channel error |
|---|---|---|
| current | 377 / 400 (94%) | 6 |

Only 31 of those 377 involve a target channel above 248. **The grid of 8 is the dominant
error source, not the 248 cap.** Earlier framings of this as a saturated-channel edge case
were wrong, and the spec records that so it is not re-derived.

Concrete: `#ff0000` on `#ffffff` returns `r: 248`, so the API answers `#f80000` when asked
about `#ff0000`. Operator-observed live via `rgb(255, 0, 0)` returning `rgb(248 0 0 / 1)`.

### Prototyped target behaviour

Rounding the exact inversion to the nearest integer, clamping to `[0, 255]`, and testing a
+/-1 neighbourhood:

| | Inexact results | Worst channel error |
|---|---|---|
| integer rounding | 0 / 400 (0%) | 0 |

Same iteration count — 100 alphas x 27 candidates — so no performance cost, and it returns
earlier more often because exact matches now exist to early-return on.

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
src/colors.py            find_best_rgba_match candidate generation only
tests/test_formats.py    pinned expectations updated; reconstruction test extended
tests/test_search_accuracy.py   NEW - the property test
```

## Behaviour

Three changes inside `find_best_rgba_match`, and nothing else:

1. **Centres round to integers, not multiples of 8.** `src/colors.py:24-26` becomes
   `max(0, min(255, round(optimal_fg[j])))` per channel.
2. **The neighbourhood is +/-1, not +/-8.** `src/colors.py:29-31` iterate `(-1, 0, 1)`.
3. **The clamp bound is 255, not 248**, at both the centre and the candidate
   (`src/colors.py:32-34`).

### Early return

The existing early return is `if error < 2` (`src/colors.py:60`). It becomes `if error == 0`.

This is load-bearing, not cosmetic. Alpha is scanned ascending, so the first exact match wins
and the result is the **most transparent** alpha that reproduces the target exactly — which
is the useful answer for this app. Returning on `error < 2` would stop at a one-off result at
a low alpha even when an exact result exists further up the scan, and the measured 0/400 above
was obtained with `error == 0`. Keeping `< 2` changes the outcome.

### What must not change

`blend_channel` (`src/colors.py:4-5`), `alpha_steps=100`, the alpha formatting at
`src/colors.py:54-57`, and every branch of `rgb_to_format`. The change is confined to which
candidates get generated.

### Expect output to change for most inputs

Roughly 94% of inputs return different `rgbaValues` after this change. That is the point of
the change, not a regression. Downstream display values in `jellyfish-frontend-web` shift
accordingly.

## Testing Strategy

### The property test — the real guard

`tests/test_search_accuracy.py`: over a deterministically seeded sample of at least 200
colours, assert that `blend_channel(background, channel, alpha)` reproduces the target
exactly for all three channels. Seed explicitly so failures reproduce; never seed from the
clock.

Also assert directly that 255 is reachable — that some input yields a channel of 255 — since
its unreachability was the original symptom.

If any sampled colour cannot be reconstructed exactly, **report it rather than loosening the
assertion**. A documented exception is acceptable; a weakened test is not.

### Updating the existing pins

`test_rgba_values_are_numerically_pinned` (`tests/test_formats.py:68-81`) pins `r: 248` for
`#ff0000` and `b: 248` for `#0000ff`. Those values are wrong after this change and must be
updated. This is a deliberate change of intended behaviour, not a test bent to fit output —
and the compensating strengthening is mandatory: extend
`test_pinned_values_reconstruct_the_requested_color` (`tests/test_formats.py:84-105`) from
its current two cases to **all four**, since after this change every case reconstructs.

That extension is what converts the suite from pinning current emission into asserting the
property. Do not update the pins without it.

**Exact values are not always unique.** `#336699` at alpha 0.8 is satisfied by both `b: 127`
and `b: 128` — each blends to 153. So prefer asserting the property plus alpha, and pin exact
channel values only where the answer is provably unique, which is the alpha-1 cases
(`#ff0000`, `#0000ff`), where the foreground must equal the target.

Derive expectations by executing the implemented code, not by copying this spec. As a
cross-check only, the prototype produced:

```
#ff0000 -> r=255 g=0   b=0   a=1     (unique)
#0000ff -> r=0   g=0   b=255 a=1     (unique)
#808080 -> r=0   g=0   b=0   a=0.5
#336699 -> r=0   g=64  b=127 a=0.8   (b=128 equally valid)
```

### Hex notation pins

`#ff0000` currently round-trips to `#f80000` and will become `#ff0000`, so the `rgba` string
pins change too. The notation rules themselves — the three-row table in `../SPEC.md` — are
unaffected; only the channel values inside the strings change.

### Non-regression

Every test in the suite must pass. No test may be deleted, skipped, or have an assertion
removed. Pins may be updated only per the rule above.

## Boundaries

**Always**
- Run `python3 -m pytest` before committing; all tests pass.
- Branch from `fix/hex-format-nameerror`.
- Extend the reconstruction test to all four cases in the same commit that updates the pins.
- Seed the property test's sample deterministically.

**Ask first**
- Changing `alpha_steps`, `blend_channel`, or any `rgb_to_format` branch.
- Changing the tie-break at `src/colors.py:46-50`.
- Adding a dependency.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Weaken, skip, or delete a test to reach green, or update a pin without extending the
  reconstruction coverage.
- Commit secrets. `src/app.py:9` already holds a hardcoded Sentry DSN — leave it as is.
- Commit `venv/` or `__pycache__/` contents, or `git add -A` from the repo root.

## Success Criteria

1. `#ff0000` on `#ffffff` returns `rgbaValues` of `r: 255, g: 0, b: 0, a: 1`.
2. The property test passes over at least 200 deterministically seeded colours, every one
   reconstructing its target exactly.
3. A channel value of 255 is demonstrably reachable.
4. `test_pinned_values_reconstruct_the_requested_color` covers all four pinned colours.
5. Exact-value pins remain only where the solution is unique; others assert the property and
   alpha.
6. `src/colors.py` changes are confined to candidate generation and the early-return
   condition; `blend_channel`, `alpha_steps`, alpha formatting and `rgb_to_format` are
   untouched.
7. `python3 -m pytest` passes with no test deleted or skipped.
8. Work is committed and pushed on a branch off `fix/hex-format-nameerror`. No PR opened.

## Out of Scope (Deferred)

- **The tie-break at `src/colors.py:46-50`** prefers the *higher* alpha on equal error, which
  is backwards for a translucency tool. With an exact-match early return it is mostly
  unreachable, so it is left alone here rather than changed speculatively. Verified not to
  have the operator-precedence bug it appears to have: the parentheses keep the ternary as an
  operand of `or`, so `best_match` is set on the first candidate.
- **Alpha granularity.** `alpha_steps=100` fixes alpha to two decimal places. Finer steps
  would enlarge the reachable set further; unnecessary, since 100 steps already gave 0/400
  inexact.
- **Perceptual error metric.** Error is summed squared sRGB distance, not a perceptual
  measure. Irrelevant once matches are exact, but it would matter again if exactness were
  ever unreachable.
- Everything deferred by `../SPEC.md`.

## Note for the dependent specs

`SPEC-backend-named-colors.md` and `SPEC-backend-format-contract.md` each carry a
"results byte-identical before and after" criterion. That means unchanged by *that module's*
change, measured against whatever is on the branch when it is implemented — not unchanged
since today. This spec deliberately changes results, so a baseline captured before it must
not be reused after it.
