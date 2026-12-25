import json
import os

import pytest

from src.parsers import (
    COLOR_FORMATS,
    DETECTABLE_FORMATS,
    detect_format,
    normalize_format,
)

BASELINE_PATH = os.path.join(os.path.dirname(__file__), "baseline_results_b44312e.json")

REPRESENTATIVE = {
    "named": ("red", "white"),
    "hex": ("#ff0000", "#ffffff"),
    "rgb": ("rgb(255 0 0)", "rgb(255 255 255)"),
    "hsl": ("hsl(0 100% 50%)", "hsl(0 0% 100%)"),
    "hwb": ("hwb(0 0% 0%)", "hwb(0 100% 0%)"),
    "lab": ("lab(54.29 80.81 69.89)", "lab(100 0 0)"),
    "lch": ("lch(54.29 106.84 40.86)", "lch(100 0 0)"),
    "oklab": ("oklab(62.8% 0.2248 0.1258)", "oklab(100% 0 0)"),
    "oklch": ("oklch(62.8% 0.2577 29.23)", "oklch(100% 0 0)"),
}


def post(client, body):
    return client.post("/api/colors/", json=body)


def test_enum_contents_and_order():
    assert COLOR_FORMATS == (
        "named",
        "hex",
        "rgb",
        "hsl",
        "hwb",
        "lab",
        "lch",
        "oklab",
        "oklch",
    )
    assert "rgba" not in COLOR_FORMATS


def test_missing_color_format_is_rejected(client):
    response = post(
        client, {"backgroundColor": "#ffffff", "foregroundColor": "#ff0000"}
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "colorFormat is required."
    assert response.get_json()["status"] == "error"


def test_rgba_is_not_a_member(client):
    response = post(
        client,
        {
            "colorFormat": "rgba",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgba(255, 0, 0, 0.5)",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"].startswith("Invalid colorFormat: rgba.")


def test_unknown_format_message_names_every_member(client):
    response = post(
        client,
        {
            "colorFormat": "cmyk",
            "backgroundColor": "#ffffff",
            "foregroundColor": "#ff0000",
        },
    )

    assert response.status_code == 400

    error = response.get_json()["error"]
    assert error == (
        "Invalid colorFormat: cmyk. Expected one of: " + ", ".join(COLOR_FORMATS) + "."
    )
    for member in COLOR_FORMATS:
        assert member in error


@pytest.mark.parametrize("color_format", list(COLOR_FORMATS), ids=list(COLOR_FORMATS))
def test_every_member_accepts_a_representative_value(client, color_format):
    foreground, background = REPRESENTATIVE[color_format]

    response = post(
        client,
        {
            "colorFormat": color_format,
            "backgroundColor": background,
            "foregroundColor": foreground,
        },
    )

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == foreground


def test_rgba_value_is_accepted_under_rgb(client):
    response = post(
        client,
        {
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgba(255, 0, 0, 0.5)",
        },
    )

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "rgba(255, 0, 0, 0.5)"


def test_rgba_background_is_accepted_under_rgb(client):
    response = post(
        client,
        {
            "colorFormat": "rgb",
            "backgroundColor": "rgba(255, 255, 255, 1)",
            "foregroundColor": "rgb(255 0 0)",
        },
    )

    assert response.status_code == 200, response.get_json()


def test_background_mismatch_names_the_field(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "rgb(255, 0, 0)",
            "foregroundColor": "#ff0000",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'backgroundColor: Expected a hex color, got "rgb(255, 0, 0)".'
    )


def test_named_format_rejects_a_hex_value(client):
    response = post(
        client,
        {
            "colorFormat": "named",
            "backgroundColor": "white",
            "foregroundColor": "#ff0000",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'foregroundColor at index 0: Expected a named color, got "#ff0000".'
    )


def test_foreground_mismatch_reports_the_lowest_failing_index(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": ["#ff0000", "rgb(255 0 0)", "hsl(0 100% 50%)"],
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'foregroundColor at index 1: Expected a hex color, got "rgb(255 0 0)".'
    )


def test_background_mismatch_wins_over_foreground_mismatch(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "white",
            "foregroundColor": ["rgb(255 0 0)"],
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'backgroundColor: Expected a hex color, got "white".'
    )


def test_scalar_foreground_is_validated(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": "hsl(0 100% 50%)",
        },
    )

    assert response.status_code == 400
    assert "foregroundColor at index 0" in response.get_json()["error"]


def test_missing_color_format_is_reported_after_missing_colors(client):
    response = post(client, {"foregroundColor": "#ff0000", "colorFormat": "hex"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "backgroundColor is required."

    response = post(client, {"backgroundColor": "#ffffff", "colorFormat": "hex"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "foregroundColor is required."


def test_membership_is_checked_before_the_colour_values(client):
    response = post(
        client,
        {
            "colorFormat": "cmyk",
            "backgroundColor": "banana",
            "foregroundColor": "banana",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"].startswith("Invalid colorFormat: cmyk.")


def test_invalid_background_is_reported_before_a_mismatch(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "banana",
            "foregroundColor": "rgb(255 0 0)",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'backgroundColor: Expected a hex color, got "banana".'
    )


def test_every_detectable_format_normalizes_into_the_enum():
    detectable = set(DETECTABLE_FORMATS)

    assert {normalize_format(fmt) for fmt in detectable} == set(COLOR_FORMATS)

    for fmt in detectable:
        assert normalize_format(fmt) in COLOR_FORMATS


def test_every_enum_member_is_reachable_from_an_input():
    reached = {
        normalize_format(detect_format(foreground))
        for foreground, _ in REPRESENTATIVE.values()
    }

    assert reached == set(COLOR_FORMATS)


def test_normalize_format_only_aliases_rgba():
    assert normalize_format("rgba") == "rgb"

    for fmt in COLOR_FORMATS:
        assert normalize_format(fmt) == fmt

    assert normalize_format(None) is None


def test_validating_requests_return_results_unchanged_from_main(client):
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
