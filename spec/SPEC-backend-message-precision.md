# Spec Delta: backend-message-precision

Status: proposed
Changes: `SPEC-backend-channel-attribution.md` (V1), message tables only

## Objective

Say what was sent, not just what it was not. Two changes to channel-level messages:

```
before:  'hue' must be a number, got "Hello"
after:   'hue' must be a number, but string "Hello" was sent.
```

Naming the *type* is the point. `got "Hello"` leaves the reader to work out why `Hello` is
unacceptable where `180` is fine; `string "Hello" was sent` states the mismatch outright.

## New behaviour

### Channel-level messages

Every channel message ends with `but <what was sent> was sent.`, and names the type only
where the type is the fault:

| `reason` | `message` |
|---|---|
| `not-a-number` | `'hue' must be a number, but string "Hello" was sent.` |
| `not-finite` | `'red' must be a finite number, but "1e400" was sent.` |
| `percentage-not-allowed` | `'hue' can't be a percentage, but "50%" was sent.` |
| `angle-not-allowed` | `'lightness' can't be an angle, but "90deg" was sent.` |
| `none-not-allowed` | `'red' can't be none in comma syntax.` |

`not-finite` does not say `string`, because `1e400` *is* a number — just not a finite one, and
calling it a string would be wrong. `none-not-allowed` quotes nothing, because the offending
token is the word the sentence already contains.

One grammar across the set matters because a single colour can produce three findings at
once. Mixing `got "x"` with `but "x" was sent.` in one list reads as an oversight rather than
a distinction.

### Every message ends with a full stop

Including the colour-level ones, which are already sentences:

```
Hex colors have 3, 4, 6 or 8 digits, got 5.
"burgundy" is not a CSS color name.
Expected an hsl color, got "rgb(255 0 0)".
oklch() needs 3 values and an optional opacity, got 2.
backgroundColor must be fully opaque, got "#3b82f680".
```

Colour-level wording is otherwise unchanged — they name no channel, so the type-naming
question never arose for them.

### Hex and named are untouched

They have no channels, so they have no channel-level messages. The only change reaching them
is the full stop above.

## Success Criteria

- [ ] `rgb(Hello 0 0)` returns `'red' must be a number, but string "Hello" was sent.`
- [ ] `rgb(1e400 0 0)` says `must be a finite number` and does **not** say `string`.
- [ ] Every message in every 400 response ends with `.`, asserted by a sweep rather than
      case by case.
- [ ] `channel`, `reason`, `field`, `index`, `id`, `value` and every status code are
      unchanged. This is wording only.
- [ ] All 829 tests pass, with changes confined to asserted message strings and the stored
      baseline's `error` prose.

## Boundaries

- **Always:** keep one grammar across channel messages; keep the full stop universal.
- **Ask first:** naming a type in a message other than `not-a-number`.
- **Never:** call a non-finite number a string; change a `reason` code, a `channel` key, or
  any structural field while changing wording; re-baseline anything but prose.

## Out of Scope (Deferred)

- Colour-level wording beyond the full stop.
- `outputFormat`, still deferred.

## Open Questions

None.
