"""The response must reproduce the colour it was asked for.

test_search_accuracy.py checks the solver in isolation, on integer channels.
These checks go through the route and recomposite what the response actually
carries: the `translucent` string a browser would render, and the structured
`rgbaValues` a client might read instead.
"""

import random

import pytest

from src.parsers import parse_color, parse_to_rgb, rgb_to_format

SAMPLE_SEED = 20270101
SAMPLE_SIZE = 60

WHITE = {
    "hex": "#ffffff",
    "rgb": "rgb(255 255 255)",
    "hsl": "hsl(0 0% 100%)",
    "hwb": "hwb(0 100% 0%)",
    "lab": "lab(100 0 0)",
    "lch": "lch(100 0 0)",
    "oklab": "oklab(100% 0 0)",
    "oklch": "oklch(100% 0 0)",
}

BLACK = {
    "hex": "#000000",
    "rgb": "rgb(0 0 0)",
    "hsl": "hsl(0 0% 0%)",
    "hwb": "hwb(0 0% 100%)",
    "lab": "lab(0 0 0)",
    "lch": "lch(0 0 0)",
    "oklab": "oklab(0 0 0)",
    "oklch": "oklch(0 0 0)",
}

BACKGROUNDS = {"white": WHITE, "black": BLACK}

COLOR_FORMATS = list(WHITE)

# Colours used to check that a format's own serialisation is lossless,
# independent of the route and the solver.
ROUND_TRIP_SEED = 20270102
ROUND_TRIP_SIZE = 1500

_SOLVED: dict[tuple[str, str], list[tuple[tuple[int, int, int], dict]]] = {}


def sampled_targets():
    rng = random.Random(SAMPLE_SEED)
    return [
        (rng.randrange(256), rng.randrange(256), rng.randrange(256))
        for _ in range(SAMPLE_SIZE)
    ]


def composite(foreground_rgba, background_rgb):
    r, g, b, alpha = foreground_rgba
    return tuple(
        round(alpha * channel + (1 - alpha) * background_rgb[index])
        for index, channel in enumerate((r, g, b))
    )


def solved(client, color_format, background):
    """Every sampled target, written in this format, solved against background.

    Cached because the route is deterministic and several checks read the same
    sweep.
    """
    if (color_format, background) in _SOLVED:
        return _SOLVED[(color_format, background)]

    foregrounds = [
        rgb_to_format(*target, 1, color_format, original=None)
        for target in sampled_targets()
    ]
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": color_format,
            "backgroundColor": background,
            "foregroundColor": foregrounds,
        },
    )

    assert response.status_code == 200, response.get_json()

    results = response.get_json()["results"]
    assert len(results) == len(foregrounds)

    # Compare against what the input string actually means, not the target it
    # was rendered from, so a lossy rendering cannot make the route look wrong
    # for faithfully honouring the colour it was handed.
    sweep = [
        (parse_to_rgb(foreground), result)
        for foreground, result in zip(foregrounds, results)
    ]
    _SOLVED[(color_format, background)] = sweep
    return sweep


def drifts(client, color_format, background):
    background_rgb = parse_to_rgb(background)
    off = []

    for asked, result in solved(client, color_format, background):
        rendered = composite(parse_color(result["translucent"]), background_rgb)
        if rendered != asked:
            off.append(
                {
                    "asked": asked,
                    "translucent": result["translucent"],
                    "rendered": rendered,
                    "delta": max(abs(rendered[i] - asked[i]) for i in range(3)),
                }
            )

    return off


@pytest.mark.parametrize("color_format", COLOR_FORMATS, ids=COLOR_FORMATS)
@pytest.mark.parametrize("background", list(BACKGROUNDS), ids=list(BACKGROUNDS))
def test_translucent_string_reproduces_the_colour_exactly(
    client, color_format, background
):
    off = drifts(client, color_format, BACKGROUNDS[background][color_format])

    assert off == [], (
        f"{len(off)}/{SAMPLE_SIZE} {color_format} results did not reproduce their "
        f"colour on {background}; first: {off[:3]}"
    )


@pytest.mark.parametrize("color_format", COLOR_FORMATS, ids=COLOR_FORMATS)
@pytest.mark.parametrize("background", list(BACKGROUNDS), ids=list(BACKGROUNDS))
def test_rgba_values_reproduce_the_colour_exactly(client, color_format, background):
    resolved = BACKGROUNDS[background][color_format]
    background_rgb = parse_to_rgb(resolved)
    off = []

    for asked, result in solved(client, color_format, resolved):
        values = result["rgbaValues"]
        rendered = composite(
            (values["r"], values["g"], values["b"], values["a"]), background_rgb
        )
        if rendered != asked:
            off.append({"asked": asked, "rgbaValues": values, "rendered": rendered})

    assert off == [], (
        f"{len(off)}/{SAMPLE_SIZE} {color_format} rgbaValues did not reproduce their "
        f"colour on {background}; first: {off[:3]}"
    )


@pytest.mark.parametrize("background", list(BACKGROUNDS), ids=list(BACKGROUNDS))
def test_hex_alpha_byte_is_the_alpha_rgba_values_reports(client, background):
    """The bug that made hex composite wrong: the byte and the field disagreed."""
    disagreed = []

    for _, result in solved(client, "hex", BACKGROUNDS[background]["hex"]):
        translucent = result["translucent"]
        if len(translucent) != 9:
            continue
        encoded = int(translucent[-2:], 16)
        reported = round(result["rgbaValues"]["a"] * 255)
        if encoded != reported:
            disagreed.append(
                {"translucent": translucent, "encoded": encoded, "reported": reported}
            )

    assert disagreed == [], disagreed


def round_trip_colours():
    rng = random.Random(ROUND_TRIP_SEED)
    sampled = [
        (rng.randrange(256), rng.randrange(256), rng.randrange(256))
        for _ in range(ROUND_TRIP_SIZE)
    ]
    edges = [0, 1, 2, 127, 128, 129, 253, 254, 255]
    return sampled + [(r, g, b) for r in edges for g in edges for b in edges]


@pytest.mark.parametrize("color_format", COLOR_FORMATS, ids=COLOR_FORMATS)
def test_every_format_round_trips_its_own_serialisation(color_format):
    """Writing a colour then reading it back must not move it.

    This is the half the solver depends on: if a format cannot carry its own
    channels, no alpha the solver picks can make the response reproduce the
    colour. Checked without the route so it can cover far more colours.
    """
    lost = []

    for rgb in round_trip_colours():
        written = rgb_to_format(*rgb, 1, color_format, original=None)
        read_back = parse_to_rgb(written)
        if read_back != rgb:
            lost.append({"rgb": rgb, "written": written, "read_back": read_back})

    assert lost == [], (
        f"{len(lost)} {color_format} colours did not survive the round trip; "
        f"first: {lost[:3]}"
    )


@pytest.mark.parametrize("color_format", ("oklab", "oklch"), ids=("oklab", "oklch"))
def test_percentage_lightness_round_trips_too(color_format):
    """The lightness branch taken when the request wrote a percentage."""
    percent_original = f"{color_format}(50% 0 0)"
    lost = []

    for rgb in round_trip_colours():
        written = rgb_to_format(*rgb, 1, color_format, original=percent_original)
        assert "%" in written, written
        read_back = parse_to_rgb(written)
        if read_back != rgb:
            lost.append({"rgb": rgb, "written": written, "read_back": read_back})

    assert lost == [], (
        f"{len(lost)} {color_format} colours did not survive the round trip as "
        f"percentages; first: {lost[:3]}"
    )
