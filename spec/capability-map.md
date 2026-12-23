# Capability Map: Explicit Colour Format

Status: approved

| Module id | Repo | Responsibility | Depends on |
|---|---|---|---|
| `backend-named-colors` | `jellyfish-backend` | CSS named colour input — name->RGB table, detection, parsing, `rgba()` output | — |
| `backend-format-contract` | `jellyfish-backend` | Requires and validates `colorFormat`; 400 on mismatch; aliases `rgba()` to `rgb` | `backend-named-colors` |

**Build order:** `backend-hex-fix` (see `../SPEC.md`) -> `backend-named-colors` -> `backend-format-contract`

`backend-format-contract` depends on `backend-named-colors` because the enum contains
`named`; the contract cannot validate `colorFormat: "named"` until detection recognises
names.

`backend-hex-fix` is a precondition rather than a module of this initiative. It already has
its own spec, both changes touch the format path in `src/parsers.py`, and it establishes the
pytest baseline both modules extend.

## Frozen contract

Both modules code against this. It lives here rather than in either spec because neither
owns it alone.

```
colorFormat: "named" | "hex" | "rgb" | "hsl" | "hwb" | "lab" | "lch" | "oklab" | "oklch"
```

- Required, one per request.
- Governs `backgroundColor` and every entry in `foregroundColor`.
- A mismatch between the declared format and a submitted value returns 400, naming the
  field and — for foregrounds — the list index.
- `hex` spans 3, 4, 6 and 8 digit forms.
- `rgb` accepts both `rgb()` and `rgba()`. `rgba` is not an enum member.
- The declared format is an **assertion checked against the value**, never a parsing
  instruction. `detect_format` continues to drive `parse_to_rgb`.

## Deferred

- **`frontend-format-selector`** (`jellyfish-frontend-web`) — an explicit format selector in
  the UI, folded into the planned frontend stack revamp rather than built here. Consequence
  accepted by the operator: once `backend-format-contract` ships, the deployed frontend
  stops working, because `src/App.jsx:34-40` sends no `colorFormat`. This is a hobby
  project and deploy ordering is explicitly not a concern.

## Related, not part of this initiative

- **`backend-search-accuracy`** (`SPEC-backend-search-accuracy.md`) — replaces the
  multiple-of-8 quantisation in `find_best_rgba_match` so results reconstruct their target
  exactly. Independent of `colorFormat`, but it deliberately changes `rgbaValues` for most
  inputs, so it interacts with the byte-identical criteria in both module specs above. See
  that spec's closing note.
