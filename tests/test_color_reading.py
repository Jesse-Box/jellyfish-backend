import pytest

from src.parsers import is_valid_color, parse_color, parse_to_rgb


@pytest.mark.parametrize(
    "percent, number",
    [
        ("rgb(100% 0% 0%)", "rgb(255 0 0)"),
        ("rgb(100%, 0%, 0%)", "rgb(255, 0, 0)"),
        ("rgb(20% 40% 60%)", "rgb(51 102 153)"),
        ("lab(50% 40% -40%)", "lab(50 50 -50)"),
        ("lch(50% 40% 200)", "lch(50 60 200)"),
        ("oklab(70% 25% -25%)", "oklab(0.7 0.1 -0.1)"),
        ("oklch(70% 25% 200)", "oklch(0.7 0.1 200)"),
        ("oklch(0.7 25% 200)", "oklch(0.7 0.1 200)"),
        ("hsl(210 50% 40%)", "hsl(210 50 40)"),
        ("hwb(210 20% 40%)", "hwb(210 20 40)"),
    ],
)
def test_percentages_match_their_number_equivalent(percent, number):
    assert parse_to_rgb(percent) == parse_to_rgb(number)


def test_over_range_values_stay_within_rgb():
    assert parse_color("hsl(0 200% 50% / 50%)") == (255, 0, 0, 0.5)
    assert parse_color("rgb(300 -20 0)") == (255, 0, 0, 1)


def test_full_red_percentage_is_red():
    assert parse_to_rgb("rgb(100% 0% 0%)") == (255, 0, 0)


@pytest.mark.parametrize(
    "color",
    [
        "hsl(50% 50% 50%)",
        "oklch(0.7 0.1 50%)",
        "rgb(1 2 3 4 5)",
        "rgb(1 2 3 / nan)",
        "rgb(1 2 3 / inf)",
    ],
)
def test_meaningless_values_are_invalid(color):
    assert is_valid_color(color) is False


@pytest.mark.parametrize(
    "color, alpha",
    [
        ("red", 1),
        ("#ff0000", 1),
        ("#f008", 136 / 255),
        ("#ff000080", 128 / 255),
        ("rgb(255 0 0)", 1),
        ("rgba(255, 0, 0, 0.5)", 0.5),
        ("rgb(255 0 0 / 50%)", 0.5),
        ("rgb(255 0 0 / 0)", 0),
        ("rgb(255 0 0 / 150%)", 1),
    ],
)
def test_opacity_is_read(color, alpha):
    assert parse_color(color) == (255, 0, 0, pytest.approx(alpha))


@pytest.mark.parametrize(
    "color, background",
    [
        ("#3b82f680", "#ffffff"),
        ("#38f8", "#ffffff"),
        ("rgba(255, 0, 0, 0.5)", "rgb(255 255 255)"),
        ("rgb(255 0 0 / 0%)", "rgb(255 255 255)"),
        ("hsl(210 50% 40% / 30%)", "hsl(0 0% 100%)"),
        ("oklch(70% 0.1 200 / 0.4)", "oklch(100% 0 0)"),
    ],
)
def test_transparent_foreground_is_returned_untouched(post_colors, color, background):
    response = post_colors(color, background=background)

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    r, g, b, alpha = parse_color(color)
    assert result["original"] == color
    assert result["translucent"] == color
    assert result["rgbaValues"] == {"r": r, "g": g, "b": b, "a": round(alpha, 3)}


def test_transparent_and_solid_foregrounds_can_be_mixed(post_colors):
    response = post_colors(["#3b82f680", "#808080"])

    first, second = response.get_json()["results"]
    assert first["translucent"] == "#3b82f680"
    assert second["rgbaValues"] == {"r": 0, "g": 0, "b": 0, "a": 0.498039}


@pytest.mark.parametrize("background", ["#ffffff80", "#fff8"])
def test_transparent_background_is_rejected(post_colors, background):
    response = post_colors("#ff0000", background=background)

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        f'backgroundColor must be fully opaque, got "{background}".'
    )


@pytest.mark.parametrize("bad", [123, 1.5, True, {"a": 1}, ["#fff"]])
def test_non_text_colors_are_a_client_error(client, bad):
    for foreground, background in (
        (bad, "#ffffff"),
        ([bad], "#ffffff"),
        ("#ff0000", bad),
    ):
        if foreground == ["#fff"]:
            continue  # a plain list of colors is valid
        response = client.post(
            "/api/colors/",
            json={
                "colorFormat": "hex",
                "foregroundColor": foreground,
                "backgroundColor": background,
            },
        )
        assert response.status_code == 400, response.get_json()


@pytest.mark.parametrize(
    "body, error",
    [
        ("{bad", "Request body must be valid JSON."),
        ("", "Request body must be valid JSON."),
        ("{}", "No JSON data provided."),
        ("[1]", "Request body must be a JSON object."),
        ('"text"', "Request body must be a JSON object."),
    ],
)
def test_unusable_bodies_are_a_client_error(client, body, error):
    response = client.post("/api/colors/", data=body, content_type="application/json")

    assert response.status_code == 400

    payload = response.get_json()
    assert payload["error"] == error
    assert payload["status"] == "error"
    assert payload["errors"] == [{"field": "body", "message": error}]
    assert set(payload) == {"error", "errors", "status"}
