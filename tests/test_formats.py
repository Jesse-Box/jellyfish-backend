import pytest

WHITE_PER_FORMAT = {
    "named": "white",
    "hex": "#ffffff",
    "rgb": "rgb(255 255 255)",
    "hsl": "hsl(0 0% 100%)",
    "hwb": "hwb(0 100% 0%)",
    "lab": "lab(100 0 0)",
    "lch": "lch(100 0 0)",
    "oklab": "oklab(100% 0 0)",
    "oklch": "oklch(100% 0 0)",
}

FORMAT_CASES = [
    ("hex-3", "#f00", "hex"),
    ("hex-4", "#f00f", "hex"),
    ("hex-6", "#ff0000", "hex"),
    ("hex-8", "#ff0000ff", "hex"),
    ("rgba", "rgba(255, 0, 0, 1)", "rgb"),
    ("rgb", "rgb(255 0 0)", "rgb"),
    ("hsl", "hsl(0 100% 50%)", "hsl"),
    ("hwb", "hwb(0 0% 0%)", "hwb"),
    ("oklch", "oklch(62.8% 0.2577 29.23)", "oklch"),
    ("oklab", "oklab(62.8% 0.2248 0.1258)", "oklab"),
    ("lch", "lch(54.29 106.84 40.86)", "lch"),
    ("lab", "lab(54.29 80.81 69.89)", "lab"),
]


@pytest.mark.parametrize(
    "case, color, color_format",
    FORMAT_CASES,
    ids=[case for case, _, _ in FORMAT_CASES],
)
def test_supported_format_returns_well_formed_result(
    post_colors, case, color, color_format
):
    response = post_colors(
        color, background=WHITE_PER_FORMAT[color_format], color_format=color_format
    )

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]

    assert result["original"] == color

    values = result["rgbaValues"]
    for channel in ("r", "g", "b"):
        assert isinstance(values[channel], int)
        assert 0 <= values[channel] <= 255
    assert isinstance(values["a"], (int, float))
    assert not isinstance(values["a"], bool)
    assert 0 < values["a"] <= 1

    assert isinstance(result["translucent"], str)
    assert result["translucent"]


def test_hex_six_digit_request_succeeds_and_echoes_its_input(post_colors):
    response = post_colors("#ff0000")

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "#ff0000"


@pytest.mark.parametrize(
    "color, expected_rgba",
    [
        ("#ff0000", "#ff0000"),
        ("#f00", "#ff0000"),
        ("#808080", "#0000007f"),
        ("#f00f", "#ff0000ff"),
        ("#ff0000ff", "#ff0000ff"),
        ("#80808080", "#80808080"),
    ],
)
def test_hex_branch_output_notation(post_colors, color, expected_rgba):
    response = post_colors(color)

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["translucent"] == expected_rgba


PINNED_COLORS = ["#ff0000", "#0000ff", "#808080", "#336699"]


@pytest.mark.parametrize(
    "color, expected_values",
    [
        ("#ff0000", {"r": 255, "g": 0, "b": 0, "a": 1}),
        ("#0000ff", {"r": 0, "g": 0, "b": 255, "a": 1}),
    ],
)
def test_rgba_values_are_numerically_pinned(post_colors, color, expected_values):
    response = post_colors(color)

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["rgbaValues"] == expected_values


@pytest.mark.parametrize(
    "color, expected_alpha",
    [
        ("#808080", 0.498039),
        ("#336699", 0.8),
    ],
)
def test_alpha_is_pinned_where_channels_are_not_unique(
    post_colors, color, expected_alpha
):
    response = post_colors(color)

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["rgbaValues"]["a"] == expected_alpha


@pytest.mark.parametrize("color", PINNED_COLORS)
def test_pinned_values_reconstruct_the_requested_color(post_colors, color):
    from src.colors import blend_channel
    from src.parsers import parse_to_rgb

    response = post_colors(color)

    assert response.status_code == 200, response.get_json()

    values = response.get_json()["results"][0]["rgbaValues"]
    target = parse_to_rgb(color)
    background = parse_to_rgb("#ffffff")

    blended = tuple(
        blend_channel(background[index], values[channel], values["a"])
        for index, channel in enumerate(("r", "g", "b"))
    )

    assert blended == target


def test_scalar_foreground_returns_single_result(post_colors):
    response = post_colors("#ff0000")

    assert response.status_code == 200, response.get_json()

    body = response.get_json()
    assert body["status"] == "success"
    assert body["backgroundColor"] == "#ffffff"
    assert len(body["results"]) == 1
    assert body["results"][0]["original"] == "#ff0000"


def test_list_foreground_returns_one_result_per_color(post_colors):
    colors = ["#ff0000", "#00ff00", "#f00f"]

    response = post_colors(colors)

    assert response.status_code == 200, response.get_json()

    results = response.get_json()["results"]
    assert len(results) == len(colors)
    assert [result["original"] for result in results] == colors


def test_hex_background_with_hex_foreground_does_not_error(post_colors):
    response = post_colors("#0c0b0d", background="#F7F7FF")

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "#0c0b0d"


def test_invalid_foreground_is_rejected_without_server_error(post_colors):
    response = post_colors("not-a-color", color_format="hex")

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'foregroundColor at index 0: Expected a hex color, got "not-a-color".'
    )
