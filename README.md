# 🪼 Jellyfish Backend

A Sentry Hackweek project which was entirely vibe-coded, as an exercise in learning Python by a Product Designer with entry-level engineering abilities. I encourage anyone to improve the generated code with the intention of making it faster, clearer or simpler.

Give it an opaque colour and a background colour, and it returns a translucent colour that looks the same against that background.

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

`colorFormat` must be one of `named`, `hex`, `rgb`, `hsl`, `hwb`, `lab`, `lch`, `oklab` or `oklch`, and every colour in the request must be written in that format.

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
      "rgba": "rgba(0, 0, 0, 0.5)",
      "rgbaValues": {
        "a": 0.5,
        "b": 0,
        "g": 0,
        "r": 0
      }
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
      "rgba": "rgba(64, 0, 127, 0.8)",
      "rgbaValues": {
        "a": 0.8,
        "b": 127,
        "g": 0,
        "r": 64
      }
    },
    {
      "original": "cornflowerblue",
      "rgba": "rgba(1, 81, 225, 0.61)",
      "rgbaValues": {
        "a": 0.61,
        "b": 225,
        "g": 81,
        "r": 1
      }
    }
  ],
  "status": "success"
}
```
