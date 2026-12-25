import json
import os

import pytest

from src.parsers import (
    DETECTABLE_FORMATS,
    detect_format,
    is_valid_color,
    normalize_format,
)

BASELINE_PATH = os.path.join(os.path.dirname(__file__), "baseline_results_b44312e.json")

FUNCTION_FORMATS = {
    "rgba": ("rgb", "rgba(255, 255, 255, 1)"),
    "rgb": ("rgb", "rgb(255 255 255)"),
    "hsl": ("hsl", "hsl(0 0% 100%)"),
    "hwb": ("hwb", "hwb(0 100% 0%)"),
    "oklch": ("oklch", "oklch(100% 0 0)"),
    "oklab": ("oklab", "oklab(100% 0 0)"),
    "lch": ("lch", "lch(100 0 0)"),
    "lab": ("lab", "lab(100 0 0)"),
}

MALFORMED_ARGUMENTS = {
    "empty": "{name}()",
    "non-numeric": "{name}(a b c)",
    "too-few-values": "{name}(255)",
    "separators-only": "{name}(,,)",
    "percent-only": "{name}(%)",
    "not-a-number": "{name}(nan)",
    "infinite": "{name}(inf)",
    "overflowing": "{name}(1e400)",
}

VALUE_COUNTS = {
    "empty": 0,
    "non-numeric": None,
    "too-few-values": 1,
    "separators-only": 0,
    "percent-only": 1,
    "not-a-number": 1,
    "infinite": 1,
    "overflowing": 1,
}


def first_message(name, kind):
    count = VALUE_COUNTS[kind]
    if count is None:
        channel = FIRST_CHANNEL_NAME[name]
        return f"'{channel}' must be a number, but string \"a\" was sent."
    return f"{name}() needs 3 values and an optional opacity, got {count}."


def first_reason(kind):
    return "not-a-number" if VALUE_COUNTS[kind] is None else "wrong-value-count"


FIRST_CHANNEL_NAME = {
    "rgba": "red",
    "rgb": "red",
    "hsl": "hue",
    "hwb": "hue",
    "lab": "lightness",
    "lch": "lightness",
    "oklab": "lightness",
    "oklch": "lightness",
}

MALFORMED_CASES = [
    (name, kind, template.format(name=name))
    for name in FUNCTION_FORMATS
    for kind, template in MALFORMED_ARGUMENTS.items()
]

MALFORMED_IDS = [f"{name}-{kind}" for name, kind, _ in MALFORMED_CASES]


def post(client, body):
    return client.post("/api/colors/", json=body)


def post_foreground(client, name, value):
    color_format, background = FUNCTION_FORMATS[name]
    return post(
        client,
        {
            "colorFormat": color_format,
            "backgroundColor": background,
            "foregroundColor": value,
        },
    )


def post_background(client, name, value):
    color_format, background = FUNCTION_FORMATS[name]
    return post(
        client,
        {
            "colorFormat": color_format,
            "backgroundColor": value,
            "foregroundColor": background,
        },
    )


def test_every_colour_function_format_is_covered():
    assert set(FUNCTION_FORMATS) == {
        name for name in DETECTABLE_FORMATS if name not in ("named", "hex")
    }


@pytest.mark.parametrize("name, kind, value", MALFORMED_CASES, ids=MALFORMED_IDS)
def test_malformed_foreground_is_rejected_as_invalid(client, name, kind, value):
    response = post_foreground(client, name, value)

    assert response.status_code == 400, response.get_json()
    assert response.get_json()["error"] == (
        f"foregroundColor at index 0: {first_message(name, kind)}"
    )
    assert response.get_json()["status"] == "error"


@pytest.mark.parametrize("name, kind, value", MALFORMED_CASES, ids=MALFORMED_IDS)
def test_malformed_background_is_rejected_as_invalid(client, name, kind, value):
    response = post_background(client, name, value)

    assert response.status_code == 400, response.get_json()
    assert response.get_json()["error"] == (
        f"backgroundColor: {first_message(name, kind)}"
    )
    assert response.get_json()["errors"][0]["reason"] == first_reason(kind)
    assert response.get_json()["status"] == "error"


@pytest.mark.parametrize("name, kind, value", MALFORMED_CASES, ids=MALFORMED_IDS)
def test_malformed_colour_never_returns_a_server_error(client, name, kind, value):
    for response in (
        post_foreground(client, name, value),
        post_background(client, name, value),
    ):
        assert response.status_code != 500
        assert "Internal server error" not in response.get_json()["error"]


@pytest.mark.parametrize("name, kind, value", MALFORMED_CASES, ids=MALFORMED_IDS)
def test_malformed_colour_is_not_a_valid_colour(name, kind, value):
    assert is_valid_color(value) is False


def test_malformed_entry_in_a_list_reports_its_index(client):
    response = post(
        client,
        {
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": ["rgb(255 0 0)", "rgb()", "rgb(0 0 255)"],
        },
    )

    assert response.status_code == 400, response.get_json()
    assert response.get_json()["error"] == (
        "foregroundColor at index 1: rgb() needs 3 values and an optional opacity, got 0."
    )


def test_malformed_background_is_reported_before_a_malformed_foreground(client):
    response = post(
        client,
        {
            "colorFormat": "rgb",
            "backgroundColor": "rgb()",
            "foregroundColor": "rgb(a b c)",
        },
    )

    assert response.status_code == 400, response.get_json()
    assert response.get_json()["error"] == (
        "backgroundColor: rgb() needs 3 values and an optional opacity, got 0."
    )


@pytest.mark.parametrize("name, kind, value", MALFORMED_CASES, ids=MALFORMED_IDS)
def test_malformed_colour_still_detects_as_its_function_format(name, kind, value):
    assert normalize_format(detect_format(value)) == FUNCTION_FORMATS[name][0]


@pytest.mark.parametrize("name", list(FUNCTION_FORMATS), ids=list(FUNCTION_FORMATS))
def test_well_formed_value_for_each_format_still_succeeds(client, name):
    color_format, background = FUNCTION_FORMATS[name]

    response = post(
        client,
        {
            "colorFormat": color_format,
            "backgroundColor": background,
            "foregroundColor": background,
        },
    )

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == background


def test_validating_requests_are_unchanged_by_the_malformed_input_fix(client):
    with open(BASELINE_PATH) as handle:
        baseline = json.load(handle)

    assert baseline

    for case in baseline:
        response = post(
            client,
            {
                "colorFormat": case["colorFormat"],
                "backgroundColor": case["backgroundColor"],
                "foregroundColor": case["foregroundColor"],
            },
        )

        assert response.status_code == 200, (case, response.get_json())
        assert response.get_json()["results"] == case["results"], case


EXTREME_CASES = [
    (name, template.format(name=name))
    for name in FUNCTION_FORMATS
    for template in ("{name}(1e308 1e308 1e308)", "{name}(-1e308 -1e308 -1e308)")
]
EXTREME_IDS = [value for _, value in EXTREME_CASES]


@pytest.mark.parametrize("name, value", EXTREME_CASES, ids=EXTREME_IDS)
def test_extreme_values_never_produce_a_server_error(client, name, value):
    color_format, background = FUNCTION_FORMATS[name]

    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": color_format,
            "backgroundColor": background,
            "foregroundColor": value,
        },
    )

    assert response.status_code != 500, response.get_json()
    assert response.status_code in (200, 400), response.get_json()
