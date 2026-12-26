# Capability Map: Format-Faithful Output

Status: approved

One request from the operator: a caller who declares a colour format should get that format
back. Investigation found the capability is **already built and live for seven of the nine
formats**, so this initiative closes a narrow gap rather than adding a feature.

| Module id | Repo | Responsibility | Depends on |
|---|---|---|---|
| `backend-format-output` | `jellyfish-backend` | Make the declared format govern output spelling for every format that can express alpha: `#rrggbbaa` for 3/6-digit hex, one spelling per declared format, and modern slash syntax wherever a fallback is unavoidable. | — |
| `backend-translucent-key` | both | Rename the `rgba` response key to `translucent` and drop the old name. | `backend-format-output`, and `frontend-color-groups` must have **shipped** |

**Build order:** `backend-format-output` -> (`frontend-color-groups` ships) ->
`backend-translucent-key`

`backend-translucent-key` is **deferred by operator decision**, not by technical constraint.
It is a breaking cross-repo change touching five frontend source lines and four frontend test
files, and `jellyfish-frontend-web` is mid-flight on `feat/color-groups`. The operator chose
the clean break over an additive alias, sequenced after that branch lands. Do not start it
early and do not substitute an alias for it.

## What already works, verified by execution

`rgb_to_format` (`src/parsers.py:551-613`) is a complete RGB-to-format conversion suite wired
into the response at `src/colors.py:163`. Running it directly on the result the solver returns
for gainsboro on black, `(253, 253, 253, 0.87)`, where each `in=` is that format's own
spelling of `#dcdcdc`:

```
 oklch in=oklch(0.8945 0.0000 89.876) -> oklch(0.9940 0.0000 89.876 / 0.87)
   lab in=lab(87.761 -0.000 0.000)    -> lab(99.310 -0.000 0.000 / 0.87)
   hsl in=hsl(0.0 0.0% 86.3%)         -> hsl(0.0 0.0% 99.2% / 0.87)
   hex in=#dcdcdcff                   -> #fdfdfdde
   hex in=#dcdcdc                     -> rgba(253, 253, 253, 0.87)   <- gap
 named in=gainsboro                   -> rgba(253, 253, 253, 0.87)   <- limit
```

And on `(255, 0, 0, 1)`, the opaque result for red on white:

```
   rgb in=rgb(255 0 0)                -> rgb(255 0 0 / 1)
  rgba in=rgba(255, 0, 0, 1)          -> rgba(255, 0, 0, 1)          <- leak
```

The guarantee that makes this work is `src/validation.py:131`, which rejects any value whose
detected format differs from the declared one. So by the time
`calculate_transparent_colors` runs, `detect_format(color) == colorFormat`, and feeding the
detected format to `rgb_to_format` is equivalent to feeding the declared one.

## This reverses a standing decision

Four specs fence `rgb_to_format`, and one records the opposite intent explicitly:

| Spec | Line | What it says |
|---|---|---|
| `SPEC-backend-format-contract.md` | 76-78 | "Output spelling is untouched — `rgb_to_format` still emits `rgba(...)` strings, which is what a translucent result must be spelled as." |
| `SPEC-backend-format-contract.md` | 172 | Ask first: "Changing `rgb_to_format` output spellings." |
| `SPEC-backend-named-colors.md` | 109-116, 149 | Specifies the `named` -> `rgba()` fallback as correct, and fences the other branches. |
| `SPEC-backend-angle-units.md` | 213 | "`rgb_to_format` is untouched; output spelling is unchanged." |
| `SPEC-backend-search-accuracy.md` | 95, 166 | Lists "every branch of `rgb_to_format`" among what must not change. |

The ask is therefore the "ask first" item being asked, and `backend-format-output` must say so
rather than silently crossing the fence. The reasoning behind the original decision — that a
translucent result "must be spelled as `rgba(...)`" — turns out to be true only for `named`,
and is answered rather than overridden.

## Decisions carried by both modules

- **`named` cannot round-trip, and falls back to `rgb(r g b / a)`.** A CSS keyword is a fixed
  sRGB triple with no alpha channel; there is no `red/0.5`, so the keyword must be abandoned
  below full opacity. The *spelling* of that fallback is modern slash syntax, not legacy
  `rgba(...)`, per MDN's `rgb()` reference: "`rgba()` ... is an alias for `rgb()`. They are
  exactly equivalent. It is recommended to use `rgb()`." This amends
  `SPEC-backend-named-colors.md:109-116`. `color-mix(in srgb, gainsboro 87%, transparent)` was
  considered and rejected as a new output shape for one format's sake.
- **No computed result uses legacy comma syntax.** Once `named` is modernised and
  `normalize_format` makes the `rgba` branch unreachable, nothing the solver produces is spelled
  with commas. The exception is deliberate and scoped: the already-translucent branch
  (`src/colors.py:150-156`) echoes the caller's own string, which may legitimately be
  `rgba(...)`.
- **The declared *format*, never the declared *values*.** Gamut clipping
  (`src/parsers.py:475-477`), 8-bit quantisation, and a solver that deliberately produces a
  different colour all precede format conversion. Near-achromatic hue is numerically unstable
  — `oklch(0.9 0 0)` comes back with hue `89.876`. No module here may promise a caller their
  own numbers.
- **The already-translucent branch is correct as written.** `src/colors.py:150-156` returns
  `"rgba": color` — the input echoed verbatim — when `alpha < 1`, because there is nothing to
  solve. That is trivially in the declared format. Leave it alone; it is not the gap.
- **The baseline fixture is the blast radius, and it is loaded by five test modules, not one.**
  `tests/baseline_results_b44312e.json` pins every current output spelling, and is read at
  `tests/test_color_ids.py:6`, `tests/test_channel_attribution.py:7`,
  `tests/test_angle_units.py:9`, `tests/test_format_contract.py:13` and
  `tests/test_malformed_color_functions.py:13`. The wholesale per-entry assertion lives at
  `tests/test_format_contract.py:283-299`, but all five modules fail together when a spelling
  changes — verified by execution: every one of them was red before the fixture was regenerated
  and green after. Any change here regenerates it, which retires the byte-identical criteria at
  `SPEC-backend-format-contract.md:160-161` and `:195`. Regeneration must be a reviewable diff,
  not a silent refresh.

## Deferred

- **A shared precision helper.** The nine format branches each carry an inline f-string with
  its own precision. Consolidating them is tempting while editing the function and is out of
  scope — it would change output for formats this initiative is not touching.
- **Echoing `colorFormat` in the response.** Already decided against at
  `SPEC-backend-format-contract.md:218-223` and unchanged by this work.
- **Repurposing `rgbaValues`.** Dead in the frontend — declared at
  `jellyfish-frontend-web/src/api/types.ts:5` and read nowhere outside tests — but heavily
  asserted across the backend suite. A candidate for format-native channel values one day;
  not now.
- **Unconditional `/ 1` on opaque results.** `src/parsers.py:559` appends the alpha
  unconditionally, so an opaque result reads `rgb(255 0 0 / 1)`. Valid CSS, slightly noisy,
  and entangled with the whole baseline. Not this initiative.
