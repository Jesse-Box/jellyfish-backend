# Capability Map: Validation Reporting and Presentation

Status: approved

Spans both repositories. Started from a question about one error message's wording and grew,
deliberately, once two findings landed: the problem applies to foreground colours as well as
the background, and the backend reports only the first failure of several.

| Module id | Repo | Responsibility | Depends on |
|---|---|---|---|
| `backend-color-ids` | backend | Optional client-supplied ids on each foreground colour, echoed back | — |
| `backend-validation-reporting` | backend | Report **every** invalid entry, not just the first | `backend-color-ids` |
| `backend-format-metadata` | backend | `GET /api/formats/` describing each format's name, label and example | — |
| `frontend-validation-ux` | frontend | Numbered foreground inputs, grouped per-card errors, consuming all three | all three |

**Build order:** `backend-color-ids` -> `backend-validation-reporting`, with
`backend-format-metadata` in parallel, then `frontend-validation-ux`.

## What was verified before any of this was specified

- A user typing `burgundy` under `named`, or `rgb()` under `rgb`, passes the frontend's
  shape-based validation and reaches a backend 400. These are not contrived inputs.
- With four foregrounds and two invalid, the API reports `index 1` only. Fixing it and
  resubmitting then reports `index 3`. Failures reveal themselves one at a time.
- The claim that only one error message can occur per input is wrong. There are three per
  foreground and four for the background, from two different layers.
- `src/Form/index.tsx:312` keys the foreground list by array index while supporting removal,
  so entry identity shifts under React when an entry is removed.

## Frozen contracts

Every change is **additive**. The deployed frontend must keep working untouched, with no
deploy ordering between the repositories. Requiring a new field broke the live app once
already, when `colorFormat` became mandatory.

### Request

`foregroundColor` accepts three shapes. All remain valid:

```
"#ff0000"
["#ff0000", "#00ff00"]
[{"id": "a1", "value": "#ff0000"}, {"id": "b2", "value": "#00ff00"}]
```

Ids are **client-supplied and echoed back**. Backend-generated ids would still need
positional mapping to reach the originating input, which defeats the purpose.

### Success response

`results` entries carry `id` only when the request supplied one. Every existing field keeps
its current name and meaning.

### Error response

`error` keeps its current value and wording — the first failure, as prose. A new `errors`
array sits alongside it:

```json
{
  "error": "Invalid foregroundColor format at index 1: burgundy",
  "errors": [
    {
      "field": "foregroundColor",
      "id": "b2",
      "index": 1,
      "value": "burgundy",
      "message": "Invalid foregroundColor format: burgundy"
    }
  ],
  "status": "error"
}
```

`index` is **zero-based**, matching the existing prose. `id` appears only when supplied.
Consumers should prefer `id` and fall back to `index`.

### Format metadata

```json
{
  "formats": [{"name": "hex", "label": "Hex", "example": "#ff0000"}],
  "status": "success"
}
```

## Decisions carried by every module

- **A separate endpoint for metadata, not metadata in the colours response.** The selector
  must render before any POST, so metadata riding along would be circular — a format is
  needed to submit, and the format list would only arrive after submitting.
- **The metadata request doubles as the Render warm-up.** `origin/seer/fix/backend-cold-start`
  @ `6021e7b` pings `/` on mount solely to wake the service. A `GET /api/formats/` on mount
  does the same work usefully, so that deferred branch is superseded rather than revisited.
- **Numbering is presentation only.** The UI numbers foreground inputs from 1 for humans.
  Identity is the `id`; position is `index`. The two are never conflated.
- **The backend cannot export executable validation.** Since the malformed-function fix it
  validates by attempting the parse, which is exactly why a pattern-based check was wrong.
  Metadata therefore carries names, labels and examples — not rules a client can run.
  `burgundy` is knowably invalid only by consulting the name table or asking the API.

## Deferred

- **Replacing `error` with `errors`.** A clean break is tidier and would require coordinated
  deploys. Revisit once no client reads `error`.
- **Backend-supplied validation rules a client can execute.** Not achievable by the above.
- **Per-colour `colorFormat`.** Still one declared format per request.
