# Spec: backend-angle-units — V1

Covers angle units **and** the `none` keyword: both are valid CSS the API currently refuses.

Module id: `backend-angle-units`
Status: proposed
Depends on: nothing. Prerequisite for `frontend-channel-units` in `jellyfish-frontend-web`.

## Objective

Accept CSS angle units on hue channels, and the `none` keyword everywhere, so a client can send
a value the way its user wrote it instead of having it normalised or refused.

The governing principle, from the operator: the frontend may choose not to offer a feature, but
whatever it does send, the API must accept. The backend should never be the reason a valid CSS
colour cannot be expressed.

Today every angle unit is rejected. Verified against the live API:

```
hsl(180 100% 50%)       200   bare number
hsl(180deg 100% 50%)    400   Invalid foregroundColor format
hsl(0.5turn 100% 50%)   400   Invalid foregroundColor format
```

MDN defines `<hue> = <number> | <angle>` for `hsl()`, `hwb()`, `lch()` and `oklch()`, so the
API currently refuses half of what the specification allows.

**Success looks like:** `hsl(180deg 100% 50%)`, `hsl(0.5turn …)`, `hsl(3.1416rad …)` and
`hsl(200grad …)` all return 200 and all describe the same hue.

**This is additive.** Every one of those requests returns 400 today, so no existing behaviour
changes and no client can be broken by it.

## Behaviour

### Where angles are allowed

**Hue slots only.** `_parse_number` already identifies them: `full_scale is None` marks a slot
that rejects percentages, and those are exactly the hue slots. An angle unit on any other
channel is invalid and returns 400 — `rgb(255deg 0 0)` is not a colour.

The symmetry is worth keeping deliberate: a hue slot takes a number or an angle and never a
percentage; every other slot takes a number or a percentage and never an angle.

### The units and their conversions

Converted to degrees on the way in:

| Unit | Full circle | Conversion |
|---|---|---|
| `deg` | 360 | as-is |
| `turn` | 1 | x 360 |
| `rad` | 2 pi | x 180 / pi |
| `grad` | 400 | x 0.9 |

A bare number remains valid and continues to mean degrees, exactly as now.

### The parsing trap

**`grad` ends with `rad`.** Suffix matching that tests `rad` first will read `200grad` as
200 radians — about 11459 degrees instead of 180. A silent factor-of-63 error, the same class
as treating `oklch` lightness as 0-100.

Check the longer suffix first, or match the unit as a whole token. A test must cover `grad`
specifically and assert it does **not** resolve as radians.

### Case

CSS units are case-insensitive, so `180DEG` and `0.5Turn` are valid. Match accordingly.

### Range

No clamping or wrapping. A hue outside 0-360 is accepted and passed through as the existing
code already does for bare numbers — `hsl(540 …)` works today and must keep working, so
`hsl(1.5turn …)` must too.

### The `none` keyword

Also accepted, on every channel and on alpha, modern syntax only. MDN states the equivalences
directly: `none` is 0% on R/G/B, S/L, W/B, L, C, a and b, and 0deg on hue.

```
rgb(none 0 0)           -> rgb(0 0 0)
hsl(none 100% 50%)      -> hue 0
oklch(0.628 none 29.2)  -> chroma 0
```

**Alpha is the uncertain one.** MDN says only that "the keyword `none` can be used to
explicitly specify no alpha channel", without giving a numeric equivalence the way it does for
every other channel. Establish what the CSS specification actually says before implementing it,
and **report what you found** rather than assuming 0. If it cannot be established confidently,
leave alpha's `none` unsupported and say so — a wrong guess here silently changes a colour's
opacity.

**Absence and `none` are different inputs and must stay different.** Omitting alpha is not the
same as writing `/ none`, and neither may be normalised into the other.

This is not cosmetic. Per CSS an omitted alpha defaults to fully opaque; `none` resolves to
whatever the specification says, possibly 0. If an implementation represents both with one
internal sentinel, a colour sent without alpha could come back transparent — the opacity
inverted, silently.

Verified as correct today and required to stay so:

```
sent  rgb(255 0 0)       -> original "rgb(255 0 0)"        alpha absent, not added
sent  rgb(255 0 0 / 1)   -> original "rgb(255 0 0 / 1)"    preserved as written
```

`original` and each `errors[].value` echo the submitted string verbatim. Nothing in this module
may add, remove or rewrite an alpha component in either. The `rgba` field is the computed
answer rather than an echo, and continues to carry the alpha the search produced.

A test must send the same colour twice — once with no alpha, once with `/ none` — and assert
the two are distinguishable in both `original` and the result.

`none` is **not** valid in the legacy comma-separated syntax for `rgb()` or `hsl()`. Rejecting
it there is correct, and worth a test since the parser does not currently distinguish the two
syntaxes.

## Tech Stack

Inherits the repo: Python 3.13, Flask, pip, pytest, Ruff, mypy. No new dependency; `math` is
already imported for `isfinite`.

## Commands

```
Test:       python3 -m pytest
Typecheck:  python3 -m mypy
Lint:       python3 -m ruff check .
Format:     python3 -m ruff format --check .
```

## Project Structure

```
src/parsers.py              _parse_number gains angle handling
tests/test_angle_units.py   NEW
```

## Testing Strategy

Route-level through the Flask test client, following the existing suite's conventions, plus
direct parser assertions where a unit conversion is the thing under test.

Required coverage:
- Each of `deg`, `turn`, `rad`, `grad` accepted on a hue slot, for every hue-bearing format:
  `hsl`, `hwb`, `lch`, `oklch`.
- **All four units describing the same hue produce the same RGB** — `180deg`, `0.5turn`,
  `3.1416rad` and `200grad` against the same background. This is the test that proves the
  conversions rather than merely exercising them.
- **`grad` does not resolve as radians.** Assert `200grad` gives 180 degrees, not 11459.
- Units are case-insensitive.
- An angle unit on a non-hue channel returns 400, per format.
- A percentage on a hue slot still returns 400 — unchanged.
- A bare hue number still works, including out-of-range values such as `540`.
- `none` accepted on every channel of every format, resolving to 0, and to 0 degrees on hue.
- `none` in legacy comma-separated `rgb()` and `hsl()` still returns 400.
- Whatever was established about alpha's `none` is covered by a test, or its absence is
  explained in the report.
- **No regression**: `tests/baseline_results_b44312e.json` and the error baseline both still
  match.

## Code Style

Match `src/parsers.py`. Annotate the public surface; mypy is configured and gating. Where a
comment already exists at a site being edited, keep one there describing present behaviour.

## Boundaries

**Always**
- Run all four gates before committing. Baseline: 628 tests.
- Keep angle units confined to hue slots.
- Check the `grad` suffix before `rad`.

**Ask first**
- Clamping or wrapping hue into 0-360.
- Supporting `none` on alpha if the specification turns out to be ambiguous.
- Accepting angle units anywhere other than a hue slot.
- Any change to the response shape.

**Never**
- Push `main`, or force-push a branch with an open PR.
- Open, merge, or close a pull request.
- Reject a bare hue number, or any input that works today.
- Normalise an omitted alpha into `none`, or `none` into an omitted alpha.
- Represent "no alpha supplied" and "alpha is none" with the same internal value.
- Use `Any`, `type: ignore`, or weaken a test to reach green.
- `git add -A` from the repo root.

## Success Criteria

1. `deg`, `turn`, `rad` and `grad` are accepted on hue slots for all four hue-bearing formats.
2. All four units describing the same hue produce identical RGB.
3. `200grad` resolves to 180 degrees, proven by a test, and never as radians.
4. Units are case-insensitive.
5. Angle units on non-hue channels return 400.
6. Percentages on hue slots still return 400.
7. `none` is accepted on every channel, resolving to 0, and rejected in legacy comma syntax.
8. An omitted alpha and an explicit `none` remain distinguishable in `original` and in the
   result, proven by a test sending both.
9. Bare hue numbers, including out-of-range ones, still work.
10. Both stored baselines still match.
11. All four gates pass.
12. Committed and pushed. No PR opened.

## Out of Scope (Deferred)

- **Clamping or wrapping hue.** Out-of-range hues pass through as they do today.
- **Angle units on non-hue channels.** Not meaningful.
- **Emitting angle units in responses.** `rgb_to_format` is untouched; output spelling is
  unchanged.
