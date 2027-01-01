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

# Formats that serialise every channel losslessly, so a reparsed string
# recomposites to the colour it was solved for.
EXACT_FORMATS = ("hex", "rgb", "hsl", "lab", "lch")

# hwb writes whiteness and blackness to one decimal place, oklab its axes to
# four and oklch its hue to three, so a reparsed string can sit one unit from
# the colour it was solved for.
QUANTISED_FORMATS = ("hwb", "oklab", "oklch")

CHANNEL_TOLERANCE = 1

# Guards the rate as well as the size of the drift, since a bound alone would
# still pass if every case started drifting. No format sits below 98.3% here.
EXACT_RATE_FLOOR = 0.95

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


@pytest.mark.parametrize("color_format", EXACT_FORMATS, ids=EXACT_FORMATS)
@pytest.mark.parametrize("background", list(BACKGROUNDS), ids=list(BACKGROUNDS))
def test_translucent_string_reproduces_the_colour_exactly(
    client, color_format, background
):
    off = drifts(client, color_format, BACKGROUNDS[background][color_format])

    assert off == [], (
        f"{len(off)}/{SAMPLE_SIZE} {color_format} results did not reproduce their "
        f"colour on {background}; first: {off[:3]}"
    )


@pytest.mark.parametrize("color_format", QUANTISED_FORMATS, ids=QUANTISED_FORMATS)
@pytest.mark.parametrize("background", list(BACKGROUNDS), ids=list(BACKGROUNDS))
def test_quantised_string_stays_within_one_channel_unit(
    client, color_format, background
):
    off = drifts(client, color_format, BACKGROUNDS[background][color_format])

    too_far = [case for case in off if case["delta"] > CHANNEL_TOLERANCE]
    assert too_far == [], (
        f"{color_format} on {background} drifted more than {CHANNEL_TOLERANCE}: "
        f"{too_far[:3]}"
    )

    exact_rate = (SAMPLE_SIZE - len(off)) / SAMPLE_SIZE
    assert exact_rate >= EXACT_RATE_FLOOR, (
        f"{color_format} on {background} reproduced {exact_rate:.1%} of its colours "
        f"exactly, below the {EXACT_RATE_FLOOR:.0%} floor; first drifts: {off[:3]}"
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
