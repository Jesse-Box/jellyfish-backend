# Spec: backend-channel-attribution — V1

Module id: `backend-channel-attribution`
Status: proposed
Depends on: `backend-validation-reporting` (the `errors` array this extends)
Consumed by: `frontend-channel-errors` in `jellyfish-frontend-web` — build this first

## Objective

When a colour fails to parse, say **which value slot** failed, **why**, and **in a sentence
a person can read** — so a client rendering one input per channel can mark only the
offending input, and a caller with no UI at all still learns what was wrong.

Today the reason is computed and then thrown away. `is_valid_color` (`src/parsers.py:88`)
wraps `parse_to_rgb` in `except (ValueError, OverflowError): return False`, so the parser's
own diagnosis never escapes. Verified by executing the parser directly:

```
'oklch(0.7 0.2 50%)' -> ValueError: Percentage not allowed here: 50%
'oklch(zz qq 50%)'   -> ValueError: could not convert string to float: 'zz'
```

The caller receives neither message. Both colours produce the same response:
`Invalid foregroundColor format: <the whole string>`.

Two separate losses, and this spec fixes both:

1. **The slot is not recorded.** `_parse_function` maps tokens to scales positionally via
   `zip(tokens, scales)`, so the index is known at the moment of failure and simply isn't
   kept.
2. **Only the first failure is reported.** The values are built in a list comprehension, so
   `oklch(zz qq 50%)` reports `zz` and stops — `qq` and `50%` are never examined.

**Success looks like:** one response that names every bad slot in every bad colour, each
with a reason a client can turn into a sentence.

## The API is a standalone contract

Every rule in this spec is enforced by this service for every caller, and none of it may
lean on a client having checked first. `jellyfish-frontend-web` is one consumer of a public
HTTP API, not a gate in front of it.

Where a client performs its own check — the frontend marking blank channel boxes before
assembling a string — that check exists to produce a better message from information the
client still holds and the request has lost. It never narrows what this service rejects. A
caller using `curl` must get the same verdict, and must be able to act on the response
without a browser's share of the context.

This is why the colour-level failures below gain a `reason` alongside the channel-level
ones: a direct consumer has no channel inputs to mark, so the code is the whole benefit.

## Behaviour

### A new `channel` and `reason` on each finding

`ValidationError` (`src/validation.py:14`) gains two optional keys. Additive, exactly as
`id` and `index` were — a client that ignores them sees today's behaviour unchanged.

```json
{
  "error": "foregroundColor at index 0: 'hue' can't be a percentage, but \"50%\" was sent.",
  "errors": [
    {
      "field": "foregroundColor",
      "index": 0,
      "id": "f1",
      "value": "oklch(0.7 0.2 50%)",
      "channel": "h",
      "reason": "percentage-not-allowed",
      "message": "'hue' can't be a percentage, but \"50%\" was sent."
    }
  ],
  "status": "error"
}
```

- **`channel`** names the slot — `"h"`, `"s"`, `"l"` — never its position. See Why a name
  below.
- **`reason`** is a closed set of machine-readable codes, for callers that branch.
- **`message`** is a readable sentence naming the channel and the fault, for callers that
  display. **This replaces the current wording** — see Messages below.

### `message` changes, deliberately

This is the one part of the change that is not additive, and it is the reason the whole
endpoint gets more useful rather than just more structured.

Every 400 today says `Invalid foregroundColor format: <the string back>`. It restates the
input and names no fault. Since this service now knows the channel and the reason, it can
say so, and a caller holding only `message` is no longer worse off than one that understands
the new codes.

Checked before deciding: the currently deployed frontend renders `errors[].message` directly
above the card (`src/Form/index.tsx:137`). So during the window where this has shipped and
the new frontend has not, users see `'red' must be a number, but string "Hello" was sent.` in place of
`Invalid foregroundColor format: rgb(Hello 0 0)` — an improvement delivered with no frontend
change. The field is the same type in the same place; only its content gets better.

### One finding per failing channel

`oklch(zz qq 50%)` returns **three** findings for one colour, sharing the same `index`,
`id` and `value`, differing in `channel` and `reason`. The existing top-level `error`
string continues to carry the first finding as prose.

This is the existing envelope shape, not a new one: findings already repeat per colour via
`index`. A second axis of repetition needs no new plural field, and the frontend's
`resolveForegroundErrors` already groups findings by colour.

### Reason codes and their messages

Channel-level codes, derived from the actual `raise` sites in `_parse_number` and `_finite`,
not invented. `{Channel}` is the channel's name from the table in Messages, lowercase and
single-quoted; the offending token is quoted back in double quotes so the caller can see
which part of their string is meant.

| Code | Raised when | Example | `message` |
|---|---|---|---|
| `not-a-number` | `float()` cannot read the token | `rgb(Hello 0 0)` | `'red' must be a number, but string "Hello" was sent.` |
| `not-finite` | the token reads as infinity or NaN | `rgb(1e400 0 0)` | `'red' must be a finite number, but "1e400" was sent.` |
| `percentage-not-allowed` | a percentage lands in a hue slot | `oklch(0.7 0.2 50%)` | `'hue' can't be a percentage, but "50%" was sent.` |
| `angle-not-allowed` | an angle lands in a non-hue slot | `oklch(90deg 0.2 30)` | `'lightness' can't be an angle, but "90deg" was sent.` |
| `none-not-allowed` | `none` appears in legacy comma syntax | `rgb(none, 0, 0)` | `'red' can't be none in comma syntax.` |

Every channel message ends `but <what was sent> was sent.`, and names the type only where the
type is the fault, so `not-finite` does not say `string` — `1e400` is a number, just not a
finite one. One grammar across the set matters because a single colour can return three
findings at once. See `SPEC-backend-message-precision.md`.

The set is closed across both tables. Adding a code is a contract change and needs a spec.

### Messages

The channel's name is owned here, because this service is the only party that knows which
slot failed and every caller needs the sentence. The names match the labels
`jellyfish-frontend-web` already shows beside each input — they must stay identical, or the
message will name a channel differently from the field it points at.

Read in CSS value order. The `channel` key is what appears on the wire; the name is what
appears in the message.

| Format | first value | second value | third value |
|---|---|---|---|
| `rgb` | `r` red | `g` green | `b` blue |
| `hsl` | `h` hue | `s` saturation | `l` lightness |
| `hwb` | `h` hue | `w` whiteness | `b` blackness |
| `lab` | `l` lightness | `a` a axis | `b` b axis |
| `lch` | `l` lightness | `c` chroma | `h` hue |
| `oklab` | `l` lightness | `a` a axis | `b` b axis |
| `oklch` | `l` lightness | `c` chroma | `h` hue |

Channel names are lowercase and wrapped in single quotes in the message. Capitalising
produced `A axis`, which fought the `lab`/`oklab` notation the field itself uses — a
lowercase `a:` addon and an accessible name reading `a axis` — leaving the message the odd
one of the three. Quoting retires the sentence-case question outright instead of
special-casing two channels, and keeps a channel name visually distinct from the caller's
echoed token: **single quotes name a channel, double quotes echo input.** This applies to
channel-level messages only; the colour-level sentences below are unquoted prose.

A failing alpha token has no channel, but its message needs a noun, so it reads `'opacity'`.

Keys are unique within a format, and the same key means different things across formats —
`l` is Lightness in `lch` but the third value of `hsl`, and `b` is Blue in `rgb` but B axis
in `lab`. So the name is looked up by **format and key together**, never by key alone.

### Why a name, not an index

An earlier draft of this spec sent `channel` as a zero-based integer. The repo owner, who
wrote the channel order, read `channel: 2` as the second value rather than the third. That
is the entire argument: if the position is ambiguous to the person who defined it, it is
worse than ambiguous to a consumer reading it cold.

An off-by-one in a position does not announce itself. Both `2` and `1` are valid indices, so
a client marks the wrong input and the message names the wrong channel — plausibly, and with
no error anywhere. A wrong *key* has nowhere to land: `"s"` is not a channel of `lch`, so it
fails closed at the lookup and is caught by the first test that runs.

It also removes the question of where counting starts from every future conversation about
this field — in a spec, in a review, and in whatever client is written next.

The top-level `error` locates the colour and then states the fault:

```
foregroundColor at index 0: 'red' must be a number, but string "Hello" was sent.
backgroundColor: 'hue' can't be a percentage, but "50%" was sent.
```

Messages are sentences about the input, never about the implementation. `could not convert
string to float: 'Hello'` is CPython's wording, varies between releases, and names a type
that exists in this service rather than in the caller's colour — it must not be forwarded.

Every 400 this endpoint can return carries a `reason`. A caller that switches on it needs no
fallback branch for "some other validation failure", which is the point of a closed set.

### What stays at the colour level — and still carries a reason

A finding **omits** `channel` whenever no single slot is responsible. It still carries a
`reason`, because a caller with no channel inputs to mark needs the diagnosis just as much:

| Failure | `reason` | `message` |
|---|---|---|
| Wrong number of values — `oklch(0.7 0.2)` | `wrong-value-count` | `oklch() needs 3 values and an optional opacity, got 2.` |
| Format mismatch — `rgb(255 0 0)` posted as `hsl` | `format-mismatch` | `Expected an hsl color, got "rgb(255 0 0)".` |
| Not a colour name — `burgundy` | `unrecognised-color` | `"burgundy" is not a CSS color name.` |
| Hex with bad characters — `#gggggg` | `hex-bad-digits` | `Hex colors use digits 0-9 and letters a-f, got "#gggggg".` |
| Hex with a bad length — `#12345` | `hex-bad-length` | `Hex colors have 3, 4, 6 or 8 digits, got 5.` |
| Background not opaque | `not-opaque` | `backgroundColor must be fully opaque, got "#3b82f680".` |
| Conversion overflows — `lab(1e308 1e308 1e308)` | `not-representable` | `"lab(1e308 1e308 1e308)" can't be represented as a color.` |

Today **all seven return the identical** `Invalid foregroundColor format: <string>`, verified
by execution — `#gggggg`, `#12345` and `burgundy` are three unrelated mistakes wearing one
message. The parser's own account of the failure is computed and then dropped.

### Hex and named

They are one value and the client renders one input, so they **never carry `channel`** —
there is nothing to misattribute, and the single field a client shows is already the right
one to mark. What they gain here is the message.

All three of these fail **format detection**, before any parsing, which is why they share one
message today. Distinguishing them uses the declared `colorFormat`, which validation already
receives:

- Declared `hex`, `#`-prefixed, characters outside `0-9a-f` → `hex-bad-digits`.
- Declared `hex`, `#`-prefixed, a length other than 3, 4, 6 or 8 → `hex-bad-length`.
- Declared `hex`, not `#`-prefixed → `format-mismatch`, not a hex-specific code. The caller
  did not send something hex-shaped.
- Declared `named`, not in `NAMED_COLORS` → `unrecognised-color`.

**`#ff00` must keep returning 200.** Verified: four digits is valid hex with alpha, so the
length rule is 3, 4, 6 or 8. A message or check saying "6 or 8" would reject a colour that
works today.

**Alpha is never a channel.** A failing fourth token produces a finding with no `channel`.
The frontend has no alpha input to mark, so attributing it would point at a field that
isn't on screen.

### The missing-value case is rejected but not attributed

A short value list is **rejected on its own merits**, by this service, for any caller.
Verified through the API with no client involved:

```
400  oklch(0.7 0.2)             400  oklch()
400  oklch(0.7)                 400  oklch(0.7 0.2 30 0.5 9)
```

What this spec does not do is name a slot for it. `oklch(0.7 0.2)` is two tokens with no
record of which third is absent — the gap has no position to report, and CSS agrees: the
whole function is invalid, not one channel of it. So the finding carries `reason:
"wrong-value-count"` and **no** `channel`.

The frontend separately marks its own blank boxes before assembling, because it still holds
the position the string has lost. That is a better message for one client, layered on top of
this rejection — never in place of it. The rule here must hold with that client absent.

## Implementation notes

`_parse_number` needs its slot index to report one, and `_parse_function` needs to stop
failing fast. The constraint worth protecting: `is_valid_color` is called in several places
and must keep returning a bool. Collect failures into a richer exception type that carries
`(channel, reason, message)` per entry, raise it from `_parse_function` once all slots have
been tried, and leave `is_valid_color` as a thin wrapper that catches it and returns
`False`. Validation then catches the same exception and reads the entries off it.

Every slot must be attempted even after one fails, which means a failing slot cannot
short-circuit the others.

The channel names belong next to `_FULL_SCALE`, keyed the same way, so the two cannot drift
apart — the scale table is already the per-format, per-slot source of truth and the names are
the same shape of data. Message construction reads `(format, channel, reason, token)` and
nothing else; keeping it a pure function of those four is what makes the message tests cheap
to write and impossible to satisfy accidentally.

`detect_format` returning `None` currently collapses every unparseable value into one
outcome. Hex and named diagnosis needs the declared `colorFormat` to tell `#gggggg` from
`burgundy`, so that branch sits in validation, where the format is already in hand, rather
than in detection, which does not receive it.

## Testing Strategy

`python3 -m pytest`, in `tests/`, matching the existing files.

Baseline before any change: **711 tests passing**. Record the new total.

Tests that must exist:

- Each reason code, for each format that can produce it, asserting `channel` **and**
  `reason` — not merely that an error occurred.
- `oklch(zz qq 50%)` returns three findings with channels `l`, `c`, `h` and the reasons
  `not-a-number`, `not-a-number`, `percentage-not-allowed`. This is the fail-fast
  regression guard.
- The key is correct per format, asserted for all three slots of all seven formats. A test
  that only checks the first slot passes against an implementation that hardcodes it, and
  one that checks a single format misses the cross-format collisions — `l` and `b` both
  mean different channels depending on the function.
- A key is never emitted that the format does not have. `"s"` must never appear on an `lch`
  finding; this is the failure mode a name makes catchable and an index does not.
- Hex, named, format-mismatch, short-token-list and non-opaque-background findings assert
  that `channel` is **absent**, not that it is null, **and** that each carries its own
  `reason` from the colour-level table. Asserting absence alone would pass against a
  response that diagnosed nothing.
- Every colour-level failure returns a **distinct** `reason`. All five currently return the
  identical `message`, so a test that only checks `reason` is present would pass against an
  implementation that returned one code for all of them.
- A short value list is rejected with 400 for each arity that can reach it — zero, one, two
  and five values — asserted at the API level. These are the cases a non-browser caller
  reaches most easily, and no client-side check is in the path.
- No success path exists for a colour the frontend would have blocked: a request the
  frontend declines to send still gets a 400 here, never a 200.
- A failing alpha token yields a finding with no `channel`.
- `lab(1e308 1e308 1e308)` still returns 400 with no `channel`, holding the line that the
  `OverflowError` path stays colour-level.
- The existing invariant holds: no input that passes format detection may produce a 5xx.
- Every `message` matches the tables above **exactly**, asserted per reason and per format.
  Loose assertions are worthless here: `assertIn('number', message)` passes for four
  different codes, and a test that only checks a 400 arrived passes against today's code.
- Channel names are asserted per format, including the collisions that prove the lookup uses
  format *and* key — `l` must read `Lightness` for `lch` but name the third value of `hsl`,
  and `b` must read `Blue` for `rgb` but `B axis` for `lab`. An implementation keyed on the
  key alone passes any test that checks one format.
- No response anywhere still contains the string `Invalid foregroundColor format` or
  `Invalid backgroundColor format`. This is the sweep that catches a path left unconverted,
  and it will fail loudly until every site is done — which is the point.
- No message contains `could not convert string to float`, `Traceback`, or a Python type
  name. CPython's wording must not reach a caller.
- `#ff00` still returns 200, guarding the 3/4/6/8 length rule.
- The stored baseline is updated **only** where a `message` string changed, and every
  `field`, `index`, `id`, `value` and status code in it is unchanged. Reviewing that diff is
  how we confirm the change hit messages and nothing else.

### What this intentionally breaks

Existing tests asserting `Invalid foregroundColor format: <string>` will fail, and they are
*expected* to — they pin the wording this spec replaces. Update them to the new strings.

The distinction that matters: a failing test here is permitted only when it asserts a
**message string**. Any failure involving a status code, a `field`, an `index`, an `id`, a
`value`, or a 200-vs-400 verdict is a regression in this work, not a licensed change, and
must be fixed rather than re-baselined.

## Boundaries

- **Always:** enforce every rule server-side for every caller; write messages as sentences
  about the caller's input; look the channel name up by format *and* key; keep `channel`
  and `reason` optional on the wire; attempt every slot before raising; run the full suite
  before pushing.
- **Ask first:** adding a reason code; changing a channel name, since the frontend shows the
  same word beside the input; changing `is_valid_color`'s signature.
- **Never:** forward a Python exception message to a caller; relax a check because a client
  also performs it; guess a channel for a short token list; attribute a channel to alpha;
  emit `channel` for hex or named; send a position where a key belongs; re-baseline a status
  code, `field`, `index` or `value` to make the suite pass.

## Success Criteria

- [ ] `POST /api/colors/` with `oklch(0.7 0.2 50%)` returns a finding with `channel: "h"` and
      `reason: "percentage-not-allowed"`.
- [ ] `oklch(zz qq 50%)` returns three findings, one per slot.
- [ ] Every colour-level failure in the table above returns a finding with no `channel` key
      and its own distinct `reason`.
- [ ] Every rejection holds for a caller using `curl` alone, with no client-side validation
      anywhere in the path.
- [ ] `rgb(Hello 0 0)` returns `channel: "r"`, `reason: "not-a-number"` and the message
      `'red' must be a number, but string "Hello" was sent.`.
- [ ] `#gggggg`, `#12345` and `burgundy` return three different reasons and three different
      messages, where today they return one of each.
- [ ] `#ff00` still returns 200.
- [ ] All 711 existing tests pass, with changes confined to asserted message strings and the
      baseline's `message` fields.
- [ ] Verified against the deployed service with `curl`, reading the messages as a consumer
      with no UI would.

## Out of Scope (Deferred)

- Range checking — `rgb(300 0 0)` currently clamps rather than failing, and this spec does
  not change that. An `out-of-range` reason would be a separate delta.
- Attributing a slot within a hex string's digits.
- `outputFormat`, still deferred from the original step 2.

## Open Questions

None. The decisions this turned on are settled: blanks are additionally caught client-side,
every bad channel is reported, this service owns the readable copy, and hex and named are
included.
