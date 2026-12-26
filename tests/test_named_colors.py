import pytest

from src.named_colors import NAMED_COLORS
from src.parsers import detect_format, parse_to_rgb

CSS_COLOR_4_NAMED_COLOR_COUNT = 148

EXISTING_FORMAT_SAMPLES = [
    ("hex", "#ff0000"),
    ("rgba", "rgba(255, 0, 0, 1)"),
    ("rgb", "rgb(255 0 0)"),
    ("hsl", "hsl(0 100% 50%)"),
    ("hwb", "hwb(0 0% 0%)"),
    ("oklch", "oklch(62.8% 0.2577 29.23)"),
    ("oklab", "oklab(62.8% 0.2248 0.1258)"),
    ("lch", "lch(54.29 106.84 40.86)"),
    ("lab", "lab(54.29 80.81 69.89)"),
]

REJECTED_KEYWORDS = ["transparent", "currentColor", "currentcolor", "CURRENTCOLOR"]


def test_table_matches_css_color_4_count():
    assert len(NAMED_COLORS) == CSS_COLOR_4_NAMED_COLOR_COUNT


def test_table_is_the_x11_set_plus_rebeccapurple():
    assert "rebeccapurple" in NAMED_COLORS
    assert NAMED_COLORS["rebeccapurple"] == (102, 51, 153)
    assert len(NAMED_COLORS) - 1 == 147


def test_table_entries_are_well_formed():
    for name, channels in NAMED_COLORS.items():
        assert name == name.lower()
        assert name.isascii() and name.isalpha()
        assert isinstance(channels, tuple) and len(channels) == 3
        for channel in channels:
            assert isinstance(channel, int)
            assert 0 <= channel <= 255


def test_table_excludes_non_color_keywords():
    assert "transparent" not in NAMED_COLORS
    assert "currentcolor" not in NAMED_COLORS


@pytest.mark.parametrize("name", ["red", "white", "rebeccapurple", "cornflowerblue"])
def test_named_color_is_detected(name):
    assert detect_format(name) == "named"


@pytest.mark.parametrize("spelling", ["red", "RED", "Red", "rEd", " red ", "  RED  "])
def test_detection_is_case_insensitive_and_whitespace_tolerant(spelling):
    assert detect_format(spelling) == "named"
    assert parse_to_rgb(spelling) == (255, 0, 0)


@pytest.mark.parametrize(
    "fmt, sample",
    EXISTING_FORMAT_SAMPLES,
    ids=[fmt for fmt, _ in EXISTING_FORMAT_SAMPLES],
)
def test_existing_formats_still_detect_unchanged(fmt, sample):
    assert detect_format(sample) == fmt


@pytest.mark.parametrize("keyword", REJECTED_KEYWORDS)
def test_rejected_keywords_are_not_detected(keyword):
    assert detect_format(keyword) is None


@pytest.mark.parametrize("name", ["red", "white", "rebeccapurple", "cornflowerblue"])
def test_named_foreground_returns_well_formed_result(post_colors, name):
    response = post_colors(name, background="white")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["original"] == name

    values = result["rgbaValues"]
    for channel in ("r", "g", "b"):
        assert isinstance(values[channel], int)
        assert 0 <= values[channel] <= 255
    assert 0 < values["a"] <= 1

    assert isinstance(result["translucent"], str)
    assert result["translucent"]


def test_named_background_with_named_foreground(post_colors):
    response = post_colors("red", background="white")

    assert response.status_code == 200, response.get_json()

    body = response.get_json()
    assert body["backgroundColor"] == "white"
    assert body["results"][0]["original"] == "red"


def test_named_background_with_hex_foreground_is_rejected(post_colors):
    response = post_colors("#ff0000", background="red", color_format="hex")

    assert response.status_code == 400
    assert (
        'backgroundColor: Expected a hex color, got "red".'
        in response.get_json()["error"]
    )


@pytest.mark.parametrize("spelling", ["RED", "Red"])
def test_uppercase_spellings_match_lowercase_values(post_colors, spelling):
    upper = post_colors(spelling, background="white")
    lower = post_colors("red", background="white")

    assert upper.status_code == 200, upper.get_json()
    assert (
        upper.get_json()["results"][0]["rgbaValues"]
        == (lower.get_json()["results"][0]["rgbaValues"])
    )


def test_named_color_in_a_multi_entry_foreground_list(post_colors):
    colors = ["red", "rebeccapurple", "cornflowerblue"]

    response = post_colors(colors, background="white")

    assert response.status_code == 200, response.get_json()

    results = response.get_json()["results"]
    assert len(results) == len(colors)
    assert [result["original"] for result in results] == colors


def test_full_opacity_named_color_echoes_the_name(post_colors):
    response = post_colors("red", background="white")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["rgbaValues"]["a"] == 1
    assert result["translucent"] == "red"


def test_translucent_named_color_falls_back_to_modern_rgb(post_colors):
    response = post_colors("rebeccapurple", background="white")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    values = result["rgbaValues"]
    assert values["a"] < 1
    assert result["translucent"] == (
        f"rgb({values['r']} {values['g']} {values['b']} / {values['a']})"
    )


@pytest.mark.parametrize("keyword", REJECTED_KEYWORDS)
def test_rejected_keyword_as_foreground_returns_400(post_colors, keyword):
    response = post_colors(keyword, color_format="hex")

    assert response.status_code == 400
    assert (
        f'foregroundColor at index 0: Expected a hex color, got "{keyword}".'
        in (response.get_json()["error"])
    )


@pytest.mark.parametrize("keyword", REJECTED_KEYWORDS)
def test_rejected_keyword_as_background_returns_400(post_colors, keyword):
    response = post_colors("red", background=keyword)

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        f'backgroundColor: "{keyword}" is not a CSS color name.'
    )


def test_non_color_word_as_foreground_returns_400(post_colors):
    response = post_colors("banana", color_format="hex")

    assert response.status_code == 400
    assert (
        'foregroundColor at index 0: Expected a hex color, got "banana".'
        in (response.get_json()["error"])
    )


def test_non_color_word_as_background_returns_400(post_colors):
    response = post_colors("red", background="banana")

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'backgroundColor: "banana" is not a CSS color name.'
    )
