import pytest

HEX_WHITE = "#ffffff"

CHANNEL_REASONS = {
    "not-a-number",
    "not-finite",
    "percentage-not-allowed",
    "angle-not-allowed",
    "none-not-allowed",
}

COLOUR_REASONS = {
    "wrong-value-count",
    "format-mismatch",
    "unrecognised-color",
    "hex-bad-digits",
    "hex-bad-length",
    "not-opaque",
    "not-representable",
}

RAW_BODIES = [
    ("hi", "text/plain"),
    ("{nope", "application/json"),
]

JSON_BODIES = [
    {},
    [1, 2],
    {"foregroundColor": "#ff0000", "colorFormat": "hex"},
    {"backgroundColor": HEX_WHITE, "colorFormat": "hex"},
    {"backgroundColor": HEX_WHITE, "foregroundColor": "#ff0000"},
    {"colorFormat": "cmyk", "backgroundColor": HEX_WHITE, "foregroundColor": "#ff0000"},
    {
        "colorFormat": "hex",
        "backgroundColor": HEX_WHITE,
        "foregroundColor": ["#ff0000", {"id": "a", "value": "#00ff00"}],
    },
    {
        "colorFormat": "hex",
        "backgroundColor": HEX_WHITE,
        "foregroundColor": [{"id": "a", "value": "#ff0000"}, 5],
    },
    {
        "colorFormat": "hex",
        "backgroundColor": HEX_WHITE,
        "foregroundColor": [{"id": "a"}],
    },
    {
        "colorFormat": "hex",
        "backgroundColor": HEX_WHITE,
        "foregroundColor": [{"id": "a", "value": 255}],
    },
    {
        "colorFormat": "hex",
        "backgroundColor": HEX_WHITE,
        "foregroundColor": [{"id": " ", "value": "#ff0000"}],
    },
    {
        "colorFormat": "hex",
        "backgroundColor": HEX_WHITE,
        "foregroundColor": [
            {"id": "a", "value": "#ff0000"},
            {"id": "a", "value": "#00ff00"},
        ],
    },
    {"colorFormat": "hex", "backgroundColor": HEX_WHITE, "foregroundColor": "#gggggg"},
    {"colorFormat": "hex", "backgroundColor": HEX_WHITE, "foregroundColor": "#12345"},
    {"colorFormat": "hex", "backgroundColor": HEX_WHITE, "foregroundColor": "ffffff"},
    {"colorFormat": "named", "backgroundColor": "white", "foregroundColor": "burgundy"},
    {
        "colorFormat": "hsl",
        "backgroundColor": "hsl(0 0% 100%)",
        "foregroundColor": "rgb(255 0 0)",
    },
    {
        "colorFormat": "oklch",
        "backgroundColor": "oklch(100% 0 0)",
        "foregroundColor": "oklch(0.7 0.2)",
    },
    {
        "colorFormat": "hex",
        "backgroundColor": "#3b82f680",
        "foregroundColor": "#ff0000",
    },
    {
        "colorFormat": "lab",
        "backgroundColor": "lab(100 0 0)",
        "foregroundColor": "lab(1e308 1e308 1e308)",
    },
    {
        "colorFormat": "rgb",
        "backgroundColor": "rgb(255 255 255)",
        "foregroundColor": "rgb(Hello 0 0)",
    },
    {
        "colorFormat": "rgb",
        "backgroundColor": "rgb(255 255 255)",
        "foregroundColor": "rgb(1e400 0 0)",
    },
    {
        "colorFormat": "oklch",
        "backgroundColor": "oklch(100% 0 0)",
        "foregroundColor": "oklch(0.7 0.2 50%)",
    },
    {
        "colorFormat": "oklch",
        "backgroundColor": "oklch(100% 0 0)",
        "foregroundColor": "oklch(90deg 0.2 30)",
    },
    {
        "colorFormat": "rgb",
        "backgroundColor": "rgb(255 255 255)",
        "foregroundColor": "rgb(none, 0, 0)",
    },
    {
        "colorFormat": "oklch",
        "backgroundColor": "oklch(100% 0 0)",
        "foregroundColor": "oklch(zz qq 50%)",
    },
    {
        "colorFormat": "rgb",
        "backgroundColor": "rgb(255 255 255)",
        "foregroundColor": "rgb(255 0 0 / zz)",
    },
]


def sweep(client):
    for data, content_type in RAW_BODIES:
        yield client.post("/api/colors/", data=data, content_type=content_type)

    for body in JSON_BODIES:
        yield client.post("/api/colors/", json=body)


def test_the_sweep_only_covers_rejections(client):
    for response in sweep(client):
        assert response.status_code == 400, response.get_json()


def test_every_message_in_every_rejection_ends_with_a_full_stop(client):
    for response in sweep(client):
        body = response.get_json()

        assert body["error"].endswith("."), body["error"]

        for entry in body["errors"]:
            assert entry["message"].endswith("."), entry


def test_the_sweep_reaches_every_reason_code(client):
    reached = {
        entry["reason"]
        for response in sweep(client)
        for entry in response.get_json()["errors"]
        if "reason" in entry
    }

    assert CHANNEL_REASONS | COLOUR_REASONS <= reached, (
        CHANNEL_REASONS | COLOUR_REASONS
    ) - reached


@pytest.mark.parametrize(
    "foreground, expected",
    [
        ("rgb(Hello 0 0)", "'red' must be a number, but string \"Hello\" was sent."),
        ("rgb(zz 0 0)", "'red' must be a number, but string \"zz\" was sent."),
    ],
    ids=["Hello", "zz"],
)
def test_not_a_number_names_the_type(client, foreground, expected):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": foreground,
        },
    )

    entry = response.get_json()["errors"][0]
    assert entry["reason"] == "not-a-number"
    assert entry["message"] == expected


def test_not_finite_never_calls_a_number_a_string(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgb(1e400 0 0)",
        },
    )

    entry = response.get_json()["errors"][0]
    assert entry["reason"] == "not-finite"
    assert entry["message"] == "'red' must be a finite number, but \"1e400\" was sent."
    assert "string" not in entry["message"]


def test_no_non_finite_message_anywhere_says_string(client):
    for token in ("1e400", "inf", "-inf"):
        response = client.post(
            "/api/colors/",
            json={
                "colorFormat": "rgb",
                "backgroundColor": "rgb(255 255 255)",
                "foregroundColor": f"rgb({token} 0 0)",
            },
        )

        for entry in response.get_json()["errors"]:
            if entry["reason"] == "not-finite":
                assert "string" not in entry["message"], entry


def test_one_grammar_across_a_multi_finding_colour(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "oklch",
            "backgroundColor": "oklch(100% 0 0)",
            "foregroundColor": "oklch(zz qq 50%)",
        },
    )

    messages = [entry["message"] for entry in response.get_json()["errors"]]

    assert messages == [
        "'lightness' must be a number, but string \"zz\" was sent.",
        "'chroma' must be a number, but string \"qq\" was sent.",
        "'hue' can't be a percentage, but \"50%\" was sent.",
    ]
    assert all(message.endswith(" was sent.") for message in messages)
    assert not any("got " in message for message in messages)


def test_none_not_allowed_quotes_nothing(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgb(none, 0, 0)",
        },
    )

    entry = response.get_json()["errors"][0]
    assert entry["reason"] == "none-not-allowed"
    assert entry["message"] == "'red' can't be none in comma syntax."
    assert '"' not in entry["message"]


@pytest.mark.parametrize(
    "fmt, foreground, expected",
    [
        (
            "oklch",
            "oklch(0.7 0.2 50%)",
            "'hue' can't be a percentage, but \"50%\" was sent.",
        ),
        (
            "oklch",
            "oklch(90deg 0.2 30)",
            "'lightness' can't be an angle, but \"90deg\" was sent.",
        ),
    ],
    ids=["percentage", "angle"],
)
def test_the_remaining_channel_messages(client, fmt, foreground, expected):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": fmt,
            "backgroundColor": "oklch(100% 0 0)",
            "foregroundColor": foreground,
        },
    )

    assert response.get_json()["errors"][0]["message"] == expected


def test_alpha_keeps_the_same_grammar(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgb(255 0 0 / zz)",
        },
    )

    entry = response.get_json()["errors"][0]
    assert "channel" not in entry
    assert entry["message"] == "'opacity' must be a number, but string \"zz\" was sent."


@pytest.mark.parametrize(
    "fmt, value, expected",
    [
        ("hex", "#gggggg", 'Hex colors use digits 0-9 and letters a-f, got "#gggggg".'),
        ("hex", "#12345", "Hex colors have 3, 4, 6 or 8 digits, got 5."),
        ("named", "burgundy", '"burgundy" is not a CSS color name.'),
        ("hsl", "rgb(255 0 0)", 'Expected an hsl color, got "rgb(255 0 0)".'),
        (
            "oklch",
            "oklch(0.7 0.2)",
            "oklch() needs 3 values and an optional opacity, got 2.",
        ),
        (
            "lab",
            "lab(1e308 1e308 1e308)",
            '"lab(1e308 1e308 1e308)" can\'t be represented as a color.',
        ),
    ],
    ids=["digits", "length", "named", "mismatch", "count", "unrepresentable"],
)
def test_colour_level_wording_is_unchanged_but_for_the_full_stop(
    client, fmt, value, expected
):
    backgrounds = {
        "hex": "#ffffff",
        "named": "white",
        "hsl": "hsl(0 0% 100%)",
        "oklch": "oklch(100% 0 0)",
        "lab": "lab(100 0 0)",
    }

    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": fmt,
            "backgroundColor": backgrounds[fmt],
            "foregroundColor": value,
        },
    )

    assert response.get_json()["errors"][0]["message"] == expected


def test_non_opaque_background_wording_is_unchanged_but_for_the_full_stop(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "hex",
            "backgroundColor": "#3b82f680",
            "foregroundColor": "#ff0000",
        },
    )

    entry = response.get_json()["errors"][0]
    assert entry["reason"] == "not-opaque"
    assert entry["message"] == 'backgroundColor must be fully opaque, got "#3b82f680".'


def test_structural_fields_are_untouched_by_the_wording_change(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "oklch",
            "backgroundColor": "oklch(100% 0 0)",
            "foregroundColor": [
                {"id": "f1", "value": "oklch(0.7 0.2 30)"},
                {"id": "f2", "value": "oklch(zz qq 50%)"},
            ],
        },
    )

    assert response.status_code == 400

    errors = response.get_json()["errors"]
    assert [entry["channel"] for entry in errors] == ["l", "c", "h"]
    assert [entry["reason"] for entry in errors] == [
        "not-a-number",
        "not-a-number",
        "percentage-not-allowed",
    ]
    assert {entry["field"] for entry in errors} == {"foregroundColor"}
    assert {entry["index"] for entry in errors} == {1}
    assert {entry["id"] for entry in errors} == {"f2"}
    assert {entry["value"] for entry in errors} == {"oklch(zz qq 50%)"}
