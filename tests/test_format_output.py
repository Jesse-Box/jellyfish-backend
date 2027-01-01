import pytest

SOLVER_CASES = {
    "named": ("black", "gainsboro"),
    "hex": ("#000000", "#dcdcdc"),
    "rgb": ("rgb(0 0 0)", "rgb(220 220 220)"),
    "hsl": ("hsl(0 0% 0%)", "hsl(0 0% 86%)"),
    "hwb": ("hwb(0 0% 100%)", "hwb(0 86% 14%)"),
    "lab": ("lab(0 0 0)", "lab(87.6 0 0)"),
    "lch": ("lch(0 0 0)", "lch(87.6 0 0)"),
    "oklab": ("oklab(0 0 0)", "oklab(0.9 0 0)"),
    "oklch": ("oklch(0 0 0)", "oklch(0.9 0 0)"),
}

OWN_SPELLING = {
    "hex": "#",
    "rgb": "rgb(",
    "hsl": "hsl(",
    "hwb": "hwb(",
    "lab": "lab(",
    "lch": "lch(",
    "oklab": "oklab(",
    "oklch": "oklch(",
}

HEX_DIGIT_COUNTS = ["#ddd", "#dddf", "#dcdcdc", "#dcdcdcff"]

OPAQUE_HEX_BY_DIGIT_COUNT = ["#f00", "#f00f", "#ff0000", "#ff0000ff"]

ALPHA_QUANTISATION_BOUND = 1 / 255 / 2


def solved(post_colors, color_format):
    background, foreground = SOLVER_CASES[color_format]
    response = post_colors(foreground, background=background, color_format=color_format)

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["rgbaValues"]["a"] < 1, result

    return result


@pytest.mark.parametrize("color_format", list(OWN_SPELLING), ids=list(OWN_SPELLING))
def test_every_format_returns_its_own_spelling(post_colors, color_format):
    result = solved(post_colors, color_format)

    assert result["translucent"].startswith(OWN_SPELLING[color_format])


def test_named_is_the_one_format_that_cannot_round_trip(post_colors):
    result = solved(post_colors, "named")

    assert not result["translucent"].startswith("gainsboro")


@pytest.mark.parametrize("color", HEX_DIGIT_COUNTS, ids=HEX_DIGIT_COUNTS)
def test_translucent_hex_returns_hex_at_every_digit_count(post_colors, color):
    response = post_colors(color, background="#000000")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["rgbaValues"]["a"] < 1
    assert result["translucent"].startswith("#")


@pytest.mark.parametrize(
    "color", OPAQUE_HEX_BY_DIGIT_COUNT, ids=OPAQUE_HEX_BY_DIGIT_COUNT
)
def test_opaque_hex_returns_hex_at_every_digit_count(post_colors, color):
    response = post_colors(color, background="#ffffff")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["rgbaValues"]["a"] == 1
    assert result["translucent"].startswith("#")


@pytest.mark.parametrize(
    "color, expected_length",
    [("#f00", 7), ("#ff0000", 7), ("#f00f", 9), ("#ff0000ff", 9)],
    ids=OPAQUE_HEX_BY_DIGIT_COUNT,
)
def test_opaque_hex_preserves_the_submitted_digit_count(
    post_colors, color, expected_length
):
    response = post_colors(color, background="#ffffff")

    assert response.status_code == 200, response.get_json()
    assert len(response.get_json()["results"][0]["translucent"]) == expected_length


def test_six_digit_translucent_hex_returns_eight_digit_hex(post_colors):
    response = post_colors("#dcdcdc", background="#000000")

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["translucent"] == "#ffffffdc"


def test_translucent_hex_alpha_quantisation_is_bounded(post_colors):
    response = post_colors("#dcdcdc", background="#000000")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    recovered = int(result["translucent"][-2:], 16) / 255

    assert abs(recovered - result["rgbaValues"]["a"]) <= ALPHA_QUANTISATION_BOUND


def test_translucent_hex_reports_the_alpha_it_encodes(post_colors):
    response = post_colors("#dcdcdc", background="#000000")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["rgbaValues"] == {
        "r": 255,
        "g": 255,
        "b": 255,
        "a": 0.862745,
    }
    assert result["translucent"] == "#ffffffdc"
    assert int(result["translucent"][-2:], 16) == round(result["rgbaValues"]["a"] * 255)


@pytest.mark.parametrize(
    "background, modern_input, legacy_input, opaque",
    [
        ("rgb(0 0 0)", "rgb(220 220 220)", "rgba(220, 220, 220, 1)", False),
        ("rgb(255 255 255)", "rgb(255 0 0)", "rgba(255, 0, 0, 1)", True),
    ],
    ids=["translucent", "opaque"],
)
def test_rgb_and_rgba_input_share_one_spelling(
    post_colors, background, modern_input, legacy_input, opaque
):
    modern = post_colors(modern_input, background=background, color_format="rgb")
    legacy = post_colors(legacy_input, background=background, color_format="rgb")

    assert modern.status_code == 200, modern.get_json()
    assert legacy.status_code == 200, legacy.get_json()

    modern_result = modern.get_json()["results"][0]
    legacy_result = legacy.get_json()["results"][0]

    assert (modern_result["rgbaValues"]["a"] == 1) is opaque
    assert modern_result["translucent"] == legacy_result["translucent"]
    assert modern_result["translucent"].startswith("rgb(")


def test_translucent_named_color_uses_modern_slash_alpha(post_colors):
    result = solved(post_colors, "named")
    values = result["rgbaValues"]

    assert result["translucent"] == (
        f"rgb({values['r']} {values['g']} {values['b']} / {values['a']})"
    )


def test_opaque_named_color_echoes_the_keyword(post_colors):
    response = post_colors("red", background="white", color_format="named")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["rgbaValues"]["a"] == 1
    assert result["translucent"] == "red"


@pytest.mark.parametrize("color_format", list(SOLVER_CASES), ids=list(SOLVER_CASES))
def test_no_computed_result_uses_legacy_comma_syntax(post_colors, color_format):
    result = solved(post_colors, color_format)

    assert "rgba(" not in result["translucent"]
    assert "," not in result["translucent"]


def test_already_translucent_input_is_echoed_verbatim(post_colors):
    submitted = "rgba(255, 0, 0, 0.5)"

    response = post_colors(submitted, background="rgb(0 0 0)", color_format="rgb")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["translucent"] == submitted
    assert result["original"] == submitted
