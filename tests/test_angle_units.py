import json
import os

import pytest

from src.parsers import parse_color, parse_to_rgb

RESULTS_BASELINE = os.path.join(
    os.path.dirname(__file__), "baseline_results_b44312e.json"
)
ERROR_BASELINE = os.path.join(os.path.dirname(__file__), "error_baseline_78e4b29.json")

WHITE_PER_FORMAT = {
    "rgb": "rgb(255 255 255)",
    "hsl": "hsl(0 0% 100%)",
    "hwb": "hwb(0 100% 0%)",
    "lab": "lab(100 0 0)",
    "lch": "lch(100 0 0)",
    "oklab": "oklab(100% 0 0)",
    "oklch": "oklch(100% 0 0)",
}

HUE_FORMATS = {
    "hsl": "hsl({angle} 100% 50%)",
    "hwb": "hwb({angle} 0% 0%)",
    "lch": "lch(54.29 106.84 {angle})",
    "oklch": "oklch(0.628 0.2577 {angle})",
}

ANGLE_UNITS = ["deg", "turn", "rad", "grad"]

SAME_HUE = ["180deg", "0.5turn", "3.1416rad", "200grad"]

NON_HUE_SLOTS = [
    ("rgb", "rgb(255deg 0 0)"),
    ("rgb", "rgb(255 0deg 0)"),
    ("hsl", "hsl(0 100deg 50%)"),
    ("hsl", "hsl(0 100% 50deg)"),
    ("hwb", "hwb(0 0deg 0%)"),
    ("lab", "lab(54.29deg 80.81 69.89)"),
    ("lab", "lab(54.29 80.81deg 69.89)"),
    ("lch", "lch(54.29deg 106.84 40.86)"),
    ("lch", "lch(54.29 106.84deg 40.86)"),
    ("oklab", "oklab(0.628deg 0.2248 0.1258)"),
    ("oklch", "oklch(0.628deg 0.2577 29.23)"),
    ("oklch", "oklch(0.628 0.2577deg 29.23)"),
]

NONE_CHANNELS = [
    "rgb(none 0 0)",
    "rgb(0 none 0)",
    "rgb(0 0 none)",
    "hsl(none 100% 50%)",
    "hsl(0 none 50%)",
    "hsl(0 100% none)",
    "hwb(none 0% 0%)",
    "hwb(0 none 0%)",
    "hwb(0 0% none)",
    "lab(none 80.81 69.89)",
    "lab(54.29 none 69.89)",
    "lab(54.29 80.81 none)",
    "lch(none 106.84 40.86)",
    "lch(54.29 none 40.86)",
    "lch(54.29 106.84 none)",
    "oklab(none 0.2248 0.1258)",
    "oklab(0.628 none 0.1258)",
    "oklab(0.628 0.2248 none)",
    "oklch(none 0.2577 29.23)",
    "oklch(0.628 none 29.23)",
    "oklch(0.628 0.2577 none)",
]


def post(client, color_format, foreground, background=None):
    return client.post(
        "/api/colors/",
        json={
            "colorFormat": color_format,
            "backgroundColor": background or WHITE_PER_FORMAT[color_format],
            "foregroundColor": foreground,
        },
    )


def format_of(color):
    return color.split("(")[0].lower()


@pytest.mark.parametrize("fmt", sorted(HUE_FORMATS), ids=sorted(HUE_FORMATS))
@pytest.mark.parametrize("unit", ANGLE_UNITS, ids=ANGLE_UNITS)
def test_each_unit_is_accepted_on_each_hue_bearing_format(client, fmt, unit):
    color = HUE_FORMATS[fmt].format(angle=f"1{unit}")

    response = post(client, fmt, color)

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == color


def test_all_four_units_describing_one_hue_give_identical_rgb():
    rgbs = {parse_to_rgb(HUE_FORMATS["hsl"].format(angle=a)) for a in SAME_HUE}

    assert len(rgbs) == 1, {
        a: parse_to_rgb(HUE_FORMATS["hsl"].format(angle=a)) for a in SAME_HUE
    }


@pytest.mark.parametrize("fmt", sorted(HUE_FORMATS), ids=sorted(HUE_FORMATS))
def test_all_four_units_agree_through_the_route(client, fmt):
    values = []

    for angle in SAME_HUE:
        response = post(client, fmt, HUE_FORMATS[fmt].format(angle=angle))
        assert response.status_code == 200, response.get_json()
        values.append(response.get_json()["results"][0]["rgbaValues"])

    assert all(value == values[0] for value in values), values


def test_grad_does_not_resolve_as_radians():
    assert parse_to_rgb("hsl(200grad 100% 50%)") == parse_to_rgb("hsl(180 100% 50%)")
    assert parse_to_rgb("hsl(200grad 100% 50%)") != parse_to_rgb("hsl(200 100% 50%)")

    as_radians = 200 * 180 / 3.141592653589793

    assert parse_to_rgb("hsl(200grad 100% 50%)") != parse_to_rgb(
        f"hsl({as_radians} 100% 50%)"
    )


def test_one_grad_is_nine_tenths_of_a_degree():
    assert parse_to_rgb("lch(54.29 106.84 100grad)") == parse_to_rgb(
        "lch(54.29 106.84 90)"
    )


@pytest.mark.parametrize(
    "color",
    ["hsl(180DEG 100% 50%)", "hsl(0.5Turn 100% 50%)", "hsl(200GRAD 100% 50%)"],
    ids=["DEG", "Turn", "GRAD"],
)
def test_units_are_case_insensitive(client, color):
    response = post(client, "hsl", color)

    assert response.status_code == 200, response.get_json()
    assert (
        response.get_json()["results"][0]["rgbaValues"]
        == (
            post(client, "hsl", "hsl(180 100% 50%)").get_json()["results"][0][
                "rgbaValues"
            ]
        )
    )


@pytest.mark.parametrize(
    "fmt, color", NON_HUE_SLOTS, ids=[color for _, color in NON_HUE_SLOTS]
)
def test_angle_units_are_rejected_off_the_hue_slot(client, fmt, color):
    response = post(client, fmt, color)

    assert response.status_code == 400
    assert response.get_json()["errors"][0]["reason"] == "angle-not-allowed"


@pytest.mark.parametrize(
    "color",
    [
        "hsl(50% 100% 50%)",
        "hwb(50% 0% 0%)",
        "lch(54.29 106.84 50%)",
        "oklch(0.628 0.2577 50%)",
    ],
    ids=["hsl", "hwb", "lch", "oklch"],
)
def test_percentages_on_a_hue_slot_are_still_rejected(client, color):
    response = post(client, format_of(color), color)

    assert response.status_code == 400
    assert response.get_json()["errors"][0]["reason"] == "percentage-not-allowed"


@pytest.mark.parametrize(
    "color",
    ["hsl(180 100% 50%)", "hsl(540 100% 50%)", "hsl(-180 100% 50%)"],
    ids=["in-range", "over", "negative"],
)
def test_bare_hue_numbers_still_work(client, color):
    response = post(client, "hsl", color)

    assert response.status_code == 200, response.get_json()


def test_out_of_range_angles_are_not_clamped_or_wrapped(client):
    assert parse_to_rgb("hsl(1.5turn 100% 50%)") == parse_to_rgb("hsl(540 100% 50%)")

    response = post(client, "hsl", "hsl(1.5turn 100% 50%)")

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "hsl(1.5turn 100% 50%)"


@pytest.mark.parametrize("color", NONE_CHANNELS, ids=NONE_CHANNELS)
def test_none_is_accepted_on_every_channel(client, color):
    response = post(client, format_of(color), color)

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == color


@pytest.mark.parametrize(
    "with_none, with_zero",
    [
        ("rgb(none 0 0)", "rgb(0 0 0)"),
        ("rgb(255 none 0)", "rgb(255 0 0)"),
        ("hsl(none 100% 50%)", "hsl(0 100% 50%)"),
        ("oklch(0.628 none 29.23)", "oklch(0.628 0 29.23)"),
        ("lab(54.29 none 69.89)", "lab(54.29 0 69.89)"),
    ],
    ids=["rgb-r", "rgb-g", "hsl-hue", "oklch-chroma", "lab-a"],
)
def test_none_resolves_to_zero(with_none, with_zero):
    assert parse_color(with_none) == parse_color(with_zero)


@pytest.mark.parametrize(
    "color",
    ["rgb(none, 0, 0)", "rgb(0, none, 0)", "hsl(none, 100%, 50%)", "hsl(0, none, 50%)"],
    ids=["rgb-r", "rgb-g", "hsl-hue", "hsl-sat"],
)
def test_none_is_rejected_in_legacy_comma_syntax(client, color):
    response = post(client, format_of(color), color)

    assert response.status_code == 400
    assert response.get_json()["errors"][0]["reason"] == "none-not-allowed"


@pytest.mark.parametrize(
    "color",
    ["rgb(none 0 0)", "hsl(none 100% 50%)"],
    ids=["rgb", "hsl"],
)
def test_none_is_accepted_in_modern_space_syntax(client, color):
    response = post(client, format_of(color), color)

    assert response.status_code == 200, response.get_json()


def test_an_omitted_alpha_and_an_explicit_none_stay_distinguishable(client):
    omitted = post(client, "rgb", "rgb(255 0 0)")
    explicit = post(client, "rgb", "rgb(255 0 0 / none)")

    assert omitted.status_code == 200, omitted.get_json()
    assert explicit.status_code == 200, explicit.get_json()

    omitted_result = omitted.get_json()["results"][0]
    explicit_result = explicit.get_json()["results"][0]

    assert omitted_result["original"] == "rgb(255 0 0)"
    assert explicit_result["original"] == "rgb(255 0 0 / none)"

    assert omitted_result["rgbaValues"]["a"] == 1
    assert explicit_result["rgbaValues"]["a"] == 0
    assert omitted_result["rgbaValues"] != explicit_result["rgbaValues"]
    assert omitted_result["translucent"] != explicit_result["translucent"]


def test_alpha_none_is_fully_transparent_per_the_specification():
    assert parse_color("rgb(255 0 0 / none)") == (255, 0, 0, 0)
    assert parse_color("rgb(255 0 0)") == (255, 0, 0, 1)
    assert parse_color("rgb(255 0 0 / 0)") == (255, 0, 0, 0)


def test_an_omitted_alpha_is_never_rewritten_into_the_echo(client):
    response = post(client, "rgb", ["rgb(255 0 0)", "rgb(255 0 0 / 1)"])

    assert response.status_code == 200, response.get_json()

    originals = [result["original"] for result in response.get_json()["results"]]
    assert originals == ["rgb(255 0 0)", "rgb(255 0 0 / 1)"]


def test_errors_echo_an_angle_value_verbatim(client):
    response = post(client, "rgb", "rgb(255deg 0 0)")

    assert response.status_code == 400

    entry = response.get_json()["errors"][0]
    assert entry["value"] == "rgb(255deg 0 0)"
    assert response.get_json()["error"] == (
        "foregroundColor at index 0: 'red' can't be an angle, but \"255deg\" was sent."
    )


def test_both_stored_baselines_still_match(client):
    with open(RESULTS_BASELINE) as handle:
        results_baseline = json.load(handle)

    for case in results_baseline:
        response = client.post(
            "/api/colors/",
            json={
                "colorFormat": case["colorFormat"],
                "backgroundColor": case["backgroundColor"],
                "foregroundColor": case["foregroundColor"],
            },
        )
        assert response.status_code == 200, (case, response.get_json())
        assert response.get_json()["results"] == case["results"], case

    with open(ERROR_BASELINE) as handle:
        error_baseline = json.load(handle)

    for case in error_baseline:
        raw = case.get("raw")
        if raw is not None:
            response = client.post(
                "/api/colors/", data=raw["data"], content_type=raw["content_type"]
            )
        else:
            response = client.post("/api/colors/", json=case["body"])

        assert response.status_code == case["status"], case
        assert response.get_json()["error"] == case["error"], case
