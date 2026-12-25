import json
import os

import pytest

RESULTS_BASELINE = os.path.join(
    os.path.dirname(__file__), "baseline_results_b44312e.json"
)
ERROR_BASELINE = os.path.join(os.path.dirname(__file__), "error_baseline_78e4b29.json")

OPAQUE_WHITE = {
    "rgb": "rgb(255 255 255)",
    "hsl": "hsl(0 0% 100%)",
    "hwb": "hwb(0 100% 0%)",
    "lab": "lab(100 0 0)",
    "lch": "lch(100 0 0)",
    "oklab": "oklab(100% 0 0)",
    "oklch": "oklch(100% 0 0)",
    "hex": "#ffffff",
    "named": "white",
}

CHANNEL_KEYS = {
    "rgb": ("r", "g", "b"),
    "hsl": ("h", "s", "l"),
    "hwb": ("h", "w", "b"),
    "lab": ("l", "a", "b"),
    "lch": ("l", "c", "h"),
    "oklab": ("l", "a", "b"),
    "oklch": ("l", "c", "h"),
}

CHANNEL_NAMES = {
    "rgb": ("red", "green", "blue"),
    "hsl": ("hue", "saturation", "lightness"),
    "hwb": ("hue", "whiteness", "blackness"),
    "lab": ("lightness", "a axis", "b axis"),
    "lch": ("lightness", "chroma", "hue"),
    "oklab": ("lightness", "a axis", "b axis"),
    "oklch": ("lightness", "chroma", "hue"),
}

FUNCTION_FORMATS = sorted(CHANNEL_KEYS)

SLOT_FILLERS = {
    "rgb": ("0", "0", "0"),
    "hsl": ("0", "0%", "0%"),
    "hwb": ("0", "0%", "0%"),
    "lab": ("0", "0", "0"),
    "lch": ("0", "0", "0"),
    "oklab": ("0", "0", "0"),
    "oklch": ("0", "0", "0"),
}

HUE_SLOTS = {"hsl": 0, "hwb": 0, "lch": 2, "oklch": 2}


def colour(fmt, slot, token):
    values = list(SLOT_FILLERS[fmt])
    values[slot] = token
    return f"{fmt}({' '.join(values)})"


def post(client, color_format, foreground, background=None):
    return client.post(
        "/api/colors/",
        json={
            "colorFormat": color_format,
            "backgroundColor": background or OPAQUE_WHITE[color_format],
            "foregroundColor": foreground,
        },
    )


def only_error(response):
    errors = response.get_json()["errors"]
    assert len(errors) == 1, errors
    return errors[0]


def slot_cases(token):
    return [
        (fmt, slot, colour(fmt, slot, token))
        for fmt in FUNCTION_FORMATS
        for slot in range(3)
    ]


NOT_A_NUMBER_CASES = slot_cases("zz")
NOT_FINITE_CASES = slot_cases("1e400")

PERCENT_ON_HUE_CASES = [
    (fmt, slot, colour(fmt, slot, "50%")) for fmt, slot in HUE_SLOTS.items()
]

ANGLE_OFF_HUE_CASES = [
    (fmt, slot, colour(fmt, slot, "90deg"))
    for fmt in FUNCTION_FORMATS
    for slot in range(3)
    if HUE_SLOTS.get(fmt) != slot
]


@pytest.mark.parametrize(
    "fmt, slot, value", NOT_A_NUMBER_CASES, ids=[c[2] for c in NOT_A_NUMBER_CASES]
)
def test_not_a_number_names_its_channel(client, fmt, slot, value):
    entry = only_error(post(client, fmt, value))

    assert entry["channel"] == CHANNEL_KEYS[fmt][slot]
    assert entry["reason"] == "not-a-number"
    assert entry["message"] == (
        f"'{CHANNEL_NAMES[fmt][slot]}' must be a number, but string \"zz\" was sent."
    )


@pytest.mark.parametrize(
    "fmt, slot, value", NOT_FINITE_CASES, ids=[c[2] for c in NOT_FINITE_CASES]
)
def test_not_finite_names_its_channel(client, fmt, slot, value):
    entry = only_error(post(client, fmt, value))

    assert entry["channel"] == CHANNEL_KEYS[fmt][slot]
    assert entry["reason"] == "not-finite"
    assert entry["message"] == (
        f"'{CHANNEL_NAMES[fmt][slot]}' must be a finite number, but \"1e400\" was sent."
    )


@pytest.mark.parametrize(
    "fmt, slot, value", PERCENT_ON_HUE_CASES, ids=[c[2] for c in PERCENT_ON_HUE_CASES]
)
def test_percentage_not_allowed_names_its_channel(client, fmt, slot, value):
    entry = only_error(post(client, fmt, value))

    assert entry["channel"] == CHANNEL_KEYS[fmt][slot]
    assert entry["reason"] == "percentage-not-allowed"
    assert entry["message"] == (
        f"'{CHANNEL_NAMES[fmt][slot]}' can't be a percentage, but \"50%\" was sent."
    )


@pytest.mark.parametrize(
    "fmt, slot, value", ANGLE_OFF_HUE_CASES, ids=[c[2] for c in ANGLE_OFF_HUE_CASES]
)
def test_angle_not_allowed_names_its_channel(client, fmt, slot, value):
    entry = only_error(post(client, fmt, value))

    assert entry["channel"] == CHANNEL_KEYS[fmt][slot]
    assert entry["reason"] == "angle-not-allowed"
    assert entry["message"] == (
        f"'{CHANNEL_NAMES[fmt][slot]}' can't be an angle, but \"90deg\" was sent."
    )


@pytest.mark.parametrize(
    "fmt, slot, value",
    [
        ("rgb", 0, "rgb(none, 0, 0)"),
        ("rgb", 1, "rgb(0, none, 0)"),
        ("rgb", 2, "rgb(0, 0, none)"),
        ("hsl", 0, "hsl(none, 0%, 0%)"),
        ("hsl", 1, "hsl(0, none, 0%)"),
        ("hsl", 2, "hsl(0, 0%, none)"),
    ],
    ids=["rgb-r", "rgb-g", "rgb-b", "hsl-h", "hsl-s", "hsl-l"],
)
def test_none_not_allowed_names_its_channel(client, fmt, slot, value):
    entry = only_error(post(client, fmt, value))

    assert entry["channel"] == CHANNEL_KEYS[fmt][slot]
    assert entry["reason"] == "none-not-allowed"
    assert (
        entry["message"]
        == f"'{CHANNEL_NAMES[fmt][slot]}' can't be none in comma syntax."
    )


def test_every_failing_slot_is_reported_not_just_the_first(client):
    response = post(client, "oklch", "oklch(zz qq 50%)")

    assert response.status_code == 400

    errors = response.get_json()["errors"]
    assert [entry["channel"] for entry in errors] == ["l", "c", "h"]
    assert [entry["reason"] for entry in errors] == [
        "not-a-number",
        "not-a-number",
        "percentage-not-allowed",
    ]
    assert [entry["message"] for entry in errors] == [
        "'lightness' must be a number, but string \"zz\" was sent.",
        "'chroma' must be a number, but string \"qq\" was sent.",
        "'hue' can't be a percentage, but \"50%\" was sent.",
    ]
    assert {entry["index"] for entry in errors} == {0}
    assert {entry["value"] for entry in errors} == {"oklch(zz qq 50%)"}


@pytest.mark.parametrize("fmt", FUNCTION_FORMATS, ids=FUNCTION_FORMATS)
def test_channel_keys_are_correct_for_every_slot_of_every_format(client, fmt):
    for slot in range(3):
        entry = only_error(post(client, fmt, colour(fmt, slot, "zz")))

        assert entry["channel"] == CHANNEL_KEYS[fmt][slot], (fmt, slot, entry)


@pytest.mark.parametrize("fmt", FUNCTION_FORMATS, ids=FUNCTION_FORMATS)
def test_a_format_never_emits_a_key_it_does_not_have(client, fmt):
    allowed = set(CHANNEL_KEYS[fmt])

    for slot in range(3):
        entry = only_error(post(client, fmt, colour(fmt, slot, "zz")))

        assert entry["channel"] in allowed, (fmt, slot, entry)


def test_lch_never_emits_a_saturation_key(client):
    for slot in range(3):
        entry = only_error(post(client, "lch", colour("lch", slot, "zz")))

        assert entry["channel"] != "s"


@pytest.mark.parametrize(
    "fmt, slot, key, name",
    [
        ("lch", 0, "l", "lightness"),
        ("hsl", 2, "l", "lightness"),
        ("rgb", 2, "b", "blue"),
        ("lab", 2, "b", "b axis"),
        ("hwb", 2, "b", "blackness"),
        ("oklab", 2, "b", "b axis"),
    ],
    ids=["lch-l", "hsl-l", "rgb-b", "lab-b", "hwb-b", "oklab-b"],
)
def test_colliding_keys_are_named_per_format(client, fmt, slot, key, name):
    entry = only_error(post(client, fmt, colour(fmt, slot, "zz")))

    assert entry["channel"] == key
    assert entry["message"] == f"'{name}' must be a number, but string \"zz\" was sent."


@pytest.mark.parametrize(
    "value, count",
    [
        ("oklch()", 0),
        ("oklch(0.7)", 1),
        ("oklch(0.7 0.2)", 2),
        ("oklch(0.7 0.2 30 0.5 9)", 5),
    ],
    ids=["zero", "one", "two", "five"],
)
def test_short_and_long_value_lists_are_rejected_without_a_channel(
    client, value, count
):
    response = post(client, "oklch", value)

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "wrong-value-count"
    assert entry["message"] == (
        f"oklch() needs 3 values and an optional opacity, got {count}."
    )


def test_format_mismatch_carries_no_channel(client):
    response = post(client, "hsl", "rgb(255 0 0)")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "format-mismatch"
    assert entry["message"] == 'Expected an hsl color, got "rgb(255 0 0)".'


def test_unrecognised_color_name_carries_no_channel(client):
    response = post(client, "named", "burgundy")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "unrecognised-color"
    assert entry["message"] == '"burgundy" is not a CSS color name.'


def test_hex_bad_digits_carries_no_channel(client):
    response = post(client, "hex", "#gggggg")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "hex-bad-digits"
    assert entry["message"] == (
        'Hex colors use digits 0-9 and letters a-f, got "#gggggg".'
    )


def test_hex_bad_length_carries_no_channel(client):
    response = post(client, "hex", "#12345")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "hex-bad-length"
    assert entry["message"] == "Hex colors have 3, 4, 6 or 8 digits, got 5."


def test_hex_without_a_hash_is_a_format_mismatch(client):
    response = post(client, "hex", "ffffff")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "format-mismatch"
    assert entry["message"] == 'Expected a hex color, got "ffffff".'


def test_non_opaque_background_carries_no_channel(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "hex",
            "backgroundColor": "#3b82f680",
            "foregroundColor": "#ff0000",
        },
    )

    assert response.status_code == 400

    entry = only_error(response)
    assert entry["field"] == "backgroundColor"
    assert "channel" not in entry
    assert entry["reason"] == "not-opaque"
    assert entry["message"] == (
        'backgroundColor must be fully opaque, got "#3b82f680".'
    )


def test_unrepresentable_conversion_carries_no_channel(client):
    response = post(client, "lab", "lab(1e308 1e308 1e308)")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "not-representable"
    assert entry["message"] == (
        '"lab(1e308 1e308 1e308)" can\'t be represented as a color.'
    )


def test_every_colour_level_failure_has_a_distinct_reason(client):
    cases = [
        ("oklch", "oklch(0.7 0.2)"),
        ("hsl", "rgb(255 0 0)"),
        ("named", "burgundy"),
        ("hex", "#gggggg"),
        ("hex", "#12345"),
        ("lab", "lab(1e308 1e308 1e308)"),
    ]

    reasons = []
    messages = []

    for fmt, value in cases:
        entry = only_error(post(client, fmt, value))
        assert "channel" not in entry
        reasons.append(entry["reason"])
        messages.append(entry["message"])

    assert len(set(reasons)) == len(cases), reasons
    assert len(set(messages)) == len(cases), messages


def test_a_failing_alpha_token_carries_no_channel(client):
    response = post(client, "rgb", "rgb(255 0 0 / zz)")

    assert response.status_code == 400

    entry = only_error(response)
    assert "channel" not in entry
    assert entry["reason"] == "not-a-number"
    assert entry["message"] == "'opacity' must be a number, but string \"zz\" was sent."


def test_hex_with_four_digits_still_succeeds(client):
    response = post(client, "hex", "#ff00")

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "#ff00"


@pytest.mark.parametrize(
    "value", ["#fff", "#ff00", "#ffffff", "#ffffff00"], ids=["3", "4", "6", "8"]
)
def test_every_valid_hex_length_still_succeeds(client, value):
    response = post(client, "hex", value)

    assert response.status_code == 200, response.get_json()


def test_prose_locates_the_colour_then_states_the_fault(client):
    response = post(client, "rgb", "rgb(Hello 0 0)")

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "foregroundColor at index 0: 'red' must be a number, but string \"Hello\" was sent."
    )

    entry = only_error(response)
    assert entry["channel"] == "r"
    assert entry["reason"] == "not-a-number"
    assert entry["message"] == "'red' must be a number, but string \"Hello\" was sent."


def test_background_prose_names_the_field(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "oklch",
            "backgroundColor": "oklch(0.7 0.2 50%)",
            "foregroundColor": "oklch(0.7 0.2 30)",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "backgroundColor: 'hue' can't be a percentage, but \"50%\" was sent."
    )


def test_channel_and_reason_are_absent_from_successful_responses(client):
    response = post(client, "rgb", "rgb(255 0 0)")

    assert response.status_code == 200, response.get_json()
    assert "errors" not in response.get_json()


def test_findings_still_carry_their_id_and_index(client):
    response = post(
        client,
        "rgb",
        [
            {"id": "f1", "value": "rgb(255 0 0)"},
            {"id": "f2", "value": "rgb(Hello 0 0)"},
        ],
    )

    assert response.status_code == 400

    entry = only_error(response)
    assert entry["field"] == "foregroundColor"
    assert entry["index"] == 1
    assert entry["id"] == "f2"
    assert entry["value"] == "rgb(Hello 0 0)"
    assert entry["channel"] == "r"


def _all_error_payloads(client):
    payloads = []

    for fmt in FUNCTION_FORMATS:
        for slot in range(3):
            for token in ("zz", "1e400", "50%", "90deg"):
                payloads.append(post(client, fmt, colour(fmt, slot, token)).get_json())

    extra = [
        ("oklch", "oklch(0.7 0.2)"),
        ("hsl", "rgb(255 0 0)"),
        ("named", "burgundy"),
        ("hex", "#gggggg"),
        ("hex", "#12345"),
        ("hex", "ffffff"),
        ("lab", "lab(1e308 1e308 1e308)"),
        ("rgb", "rgb(255 0 0 / zz)"),
        ("rgb", "rgb(none, 0, 0)"),
    ]

    for fmt, value in extra:
        payloads.append(post(client, fmt, value).get_json())

    return payloads


def test_no_response_still_carries_the_old_wording(client):
    for payload in _all_error_payloads(client):
        rendered = json.dumps(payload)
        assert "Invalid foregroundColor format" not in rendered, payload
        assert "Invalid backgroundColor format" not in rendered, payload
        assert "does not match colorFormat" not in rendered, payload


def test_no_message_leaks_python_wording(client):
    banned = [
        "could not convert string to float",
        "Traceback",
        "ValueError",
        "OverflowError",
        "float",
        "Result too large",
    ]

    for payload in _all_error_payloads(client):
        for entry in payload.get("errors", []):
            for phrase in banned:
                assert phrase not in entry["message"], entry
        assert payload.get("error") is None or all(
            phrase not in payload["error"] for phrase in banned
        ), payload


def test_no_detectable_colour_produces_a_server_error(client):
    for payload_fmt, value in [
        ("rgb", "rgb(zz zz zz)"),
        ("lab", "lab(1e308 1e308 1e308)"),
        ("oklch", "oklch(0.7 0.2)"),
        ("hsl", "hsl(none, 0%, 0%)"),
        ("rgb", "rgb(255 0 0 / zz)"),
    ]:
        response = post(client, payload_fmt, value)
        assert response.status_code == 400, (value, response.get_json())


def test_stored_results_baseline_still_matches(client):
    with open(RESULTS_BASELINE) as handle:
        baseline = json.load(handle)

    for case in baseline:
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


def test_stored_error_baseline_still_matches_on_status(client):
    with open(ERROR_BASELINE) as handle:
        baseline = json.load(handle)

    for case in baseline:
        raw = case.get("raw")
        if raw is not None:
            response = client.post(
                "/api/colors/", data=raw["data"], content_type=raw["content_type"]
            )
        else:
            response = client.post("/api/colors/", json=case["body"])

        assert response.status_code == case["status"], case
        assert response.get_json()["error"] == case["error"], case
