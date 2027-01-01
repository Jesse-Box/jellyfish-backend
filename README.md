# 🪼 Jellyfish Backend

Give it an opaque colour and a background colour, and it returns a translucent colour that looks the same against that background.

Colours can be written as a CSS named colour, hex, `rgb()`, `hsl()`, `hwb()`, `lab()`, `lch()`, `oklab()` or `oklch()`.

## Run

Requires Python 3.13.

```bash
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m src.app
```

This serves `http://127.0.0.1:5000`. Check it is up:

```bash
curl http://127.0.0.1:5000/
```

```json
{
  "message": "Jellyfish Backend",
  "status": "success"
}
```

## Tests

```bash
python3 -m pytest
```

## Usage

`POST /api/colors/` requires `colorFormat`, `backgroundColor` and `foregroundColor`. `foregroundColor` takes either a single colour or a list.

Every colour in a request must be written in the declared `colorFormat`. Each row below is the same colour, pure red:

| `colorFormat` | Syntax | Pure red |
|---|---|---|
| `named` | a CSS colour keyword | `red` |
| `hex` | 3, 4, 6 or 8 digits | `#ff0000` |
| `rgb` | `rgb(r g b)`, 0-255 | `rgb(255 0 0)` |
| `hsl` | `hsl(h s% l%)` | `hsl(0 100% 50%)` |
| `hwb` | `hwb(h w% b%)` | `hwb(0 0% 0%)` |
| `lab` | `lab(l a b)` | `lab(53.241 80.092 67.203)` |
| `lch` | `lch(l c h)` | `lch(53.241 104.552 39.999)` |
| `oklab` | `oklab(l a b)`, l is 0-1 | `oklab(0.628 0.2249 0.1258)` |
| `oklch` | `oklch(l c h)`, l is 0-1 | `oklch(0.628 0.2577 29.234)` |

Also accepted:

- Commas instead of spaces, and `rgba(...)` under `colorFormat: "rgb"` — `rgba(255, 0, 0, 0.5)`.
- Percentages in any slot except a hue — `rgb(100% 0% 0%)`, `oklch(62.8% 0.2577 29.234)`.
- Opacity, as a fourth value or after a slash — `rgb(255 0 0 / 50%)`. A colour that already has opacity is returned unchanged, with no translucent equivalent calculated.
- `backgroundColor` must be fully opaque.

A `#rrggbbaa` string carries opacity in 8 bits, so under `colorFormat: "hex"` a
calculated opacity is a multiple of 1/255 and `rgbaValues.a` reports the value
the string encodes — `0.498039`, not `0.5`. The other formats write opacity as a
decimal, so a calculated opacity comes back in hundredths.

### A single colour

```bash
curl -X POST http://127.0.0.1:5000/api/colors/ \
  -H "Content-Type: application/json" \
  -d '{"colorFormat": "hex", "backgroundColor": "#ffffff", "foregroundColor": "#808080"}'
```

```json
{
  "backgroundColor": "#ffffff",
  "results": [
    {
      "original": "#808080",
      "rgbaValues": {
        "a": 0.498039,
        "b": 0,
        "g": 0,
        "r": 0
      },
      "translucent": "#0000007f"
    }
  ],
  "status": "success"
}
```

### Several colours

```bash
curl -X POST http://127.0.0.1:5000/api/colors/ \
  -H "Content-Type: application/json" \
  -d '{"colorFormat": "named", "backgroundColor": "white", "foregroundColor": ["rebeccapurple", "cornflowerblue"]}'
```

```json
{
  "backgroundColor": "white",
  "results": [
    {
      "original": "rebeccapurple",
      "rgbaValues": {
        "a": 0.8,
        "b": 127,
        "g": 0,
        "r": 64
      },
      "translucent": "rgb(64 0 127 / 0.8)"
    },
    {
      "original": "cornflowerblue",
      "rgbaValues": {
        "a": 0.61,
        "b": 225,
        "g": 81,
        "r": 1
      },
      "translucent": "rgb(1 81 225 / 0.61)"
    }
  ],
  "status": "success"
}
```
