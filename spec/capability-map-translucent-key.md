# Capability Map: Translucent Response Key

Status: approved

The response key naming the computed colour is called `rgba`. It has been a misnomer since
`fa888fc`: it holds `oklch(...)`, `lab(...)`, `hsl(...)` and `#rrggbbaa` strings for most
formats, and since `backend-format-output` it never holds legacy `rgba(...)` for a computed
result at all. Meanwhile the frontend actively asserts that `rgba` is **not** a colour format
(`jellyfish-frontend-web/src/api/colorFormat.test.ts:41-42`). The name contradicts both repos.

| Module id | Repo | Responsibility | Depends on |
|---|---|---|---|
| `backend-translucent-key` | `jellyfish-backend` | Rename the response key `rgba` to `translucent`. Drop the old name; no alias. | — |
| `frontend-translucent-key` | `jellyfish-frontend-web` | Read `translucent` instead of `rgba`. | `backend-translucent-key` |

**Build order:** `backend-translucent-key` -> `frontend-translucent-key`

Two pull requests, one per repo, because the layers deploy independently and a single
atomic change across them is not possible.

## The deploy window is accepted

Operator decision, taken with the consequence visible. Between the two deploys the trailing
side reads a key the other is not sending, and the swatch renders with no background colour —
React drops an `undefined` inline style silently, so it fails quietly rather than throwing.

The alternative was offered and declined: have the frontend read `translucent ?? rgba` first,
then rename, then drop the fallback — three PRs, no window, and no backend alias. The operator
chose the two-PR window instead, consistent with the precedent already recorded in
`capability-map.md`, whose deferred `frontend-format-selector` entry states that once
`backend-format-contract` shipped "the deployed frontend stops working ... this is a hobby
project and deploy ordering is explicitly not a concern".

**Backend ships first** because it owns the contract, and because the frontend module can then
be written and verified against a live API rather than against a spec.

## The trap: `rgba` names two different things

**This is the one thing that will break this work if it is missed.** In both repos `rgba`
refers to *the response key* in some places and to *the CSS colour format alias* `rgba()` in
others. Only the key renames. A find-and-replace breaks colour parsing.

Sites that must **not** change, verified on `main`:

| Repo | Site | What it is |
|---|---|---|
| backend | `src/parsers.py:14` | `_PATTERNS["rgba"]` — format detection |
| backend | `src/parsers.py:87` | `normalize_format` mapping `"rgba"` -> `"rgb"` |
| backend | `src/parsers.py:518` | `if fmt in ("rgb", "rgba")` — the shared parse branch |
| backend | `src/parsers.py:573` | the `fmt == "rgba"` output branch, already unreachable |
| frontend | `src/api/channels.ts:263` | paste normalisation, `pasted === 'rgba' ? 'rgb'` |
| frontend | `src/api/colorFormat.ts:44` | `rgb: ['rgb(', 'rgba(']` format prefixes |
| frontend | `src/api/colorFormat.test.ts:41-42`, `:79` | asserts `COLOR_FORMATS` excludes `rgba` |
| frontend | `src/Form/index.test.tsx:76`, `:94` | asserts the UI never offers `rgba` |

`rgba(...)` remains a valid **value** under `colorFormat: "rgb"`, and the already-translucent
echo branch still returns a caller's own `rgba(...)` string verbatim. None of that is affected.

## Decisions carried by both modules

- **No alias, no deprecation period.** The operator chose the clean drop over an additive
  `translucent` + `rgba` pair. Do not reintroduce one as a "safe" intermediate.
- **`rgbaValues` is out of scope.** It is equally misnamed and is **dead in the frontend** —
  declared at `jellyfish-frontend-web/src/api/types.ts:5` and read nowhere outside tests — but
  it is asserted across six backend test modules and all 19 baseline fixture cases. Renaming it
  is a separate decision with its own blast radius. See *Open questions*.
- **The key is the only thing renaming.** No value, no format, no behaviour. Every response
  must be byte-identical to today apart from that one key's name.

## Open questions

1. **Does `rgbaValues` follow?** Leaving it beside `translucent` is internally inconsistent —
   `{"translucent": ..., "rgbaValues": ...}` reads oddly. Renaming it to `translucentValues`
   touches six backend test modules and 19 fixture entries for a field no frontend code reads.
   Worth deciding deliberately rather than drifting into.
2. **Does the hardcoded docstring example in `src/app.py:74` count as contract?** It is prose,
   it is already drifted in other ways, and this repo does not treat documentation as a source
   of truth — but it is the first thing a reader sees. Update it, and do not infer anything
   else from it.
