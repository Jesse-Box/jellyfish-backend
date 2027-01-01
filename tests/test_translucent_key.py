import pytest

REPRESENTATIVE = {
    "named": ("white", "red"),
    "hex": ("#ffffff", "#ff0000"),
    "rgb": ("rgb(255 255 255)", "rgb(255 0 0)"),
    "hsl": ("hsl(0 0% 100%)", "hsl(0 100% 50%)"),
    "hwb": ("hwb(0 100% 0%)", "hwb(0 0% 0%)"),
    "lab": ("lab(100 0 0)", "lab(54.29 80.81 69.89)"),
    "lch": ("lch(100 0 0)", "lch(54.29 106.84 40.86)"),
    "oklab": ("oklab(100% 0 0)", "oklab(62.8% 0.2248 0.1258)"),
    "oklch": ("oklch(100% 0 0)", "oklch(62.8% 0.2577 29.23)"),
}

EXPECTED_KEYS = {"original", "translucent", "rgbaValues"}


@pytest.mark.parametrize("color_format", list(REPRESENTATIVE), ids=list(REPRESENTATIVE))
def test_result_carries_translucent_and_no_rgba_key(post_colors, color_format):
    background, foreground = REPRESENTATIVE[color_format]

    response = post_colors(foreground, background=background, color_format=color_format)

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert "translucent" in result
    assert "rgba" not in result
    assert set(result) == EXPECTED_KEYS


def test_result_with_an_id_carries_translucent_and_no_rgba_key(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": [{"id": "a1", "value": "#808080"}],
        },
    )

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert "rgba" not in result
    assert set(result) == EXPECTED_KEYS | {"id"}
    assert result["id"] == "a1"


def test_no_response_key_anywhere_is_named_rgba(post_colors):
    response = post_colors("#808080")

    assert response.status_code == 200, response.get_json()

    body = response.get_json()
    assert "rgba" not in body
    assert all("rgba" not in result for result in body["results"])


def test_response_keys_are_serialised_alphabetically(post_colors):
    response = post_colors("#808080")

    assert response.status_code == 200, response.get_json()

    keys = list(response.get_json()["results"][0])
    assert keys == sorted(keys)
    assert keys == ["original", "rgbaValues", "translucent"]


def test_rgba_value_is_still_accepted_under_rgb(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgb",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgba(255, 0, 0, 0.5)",
        },
    )

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "rgba(255, 0, 0, 0.5)"


def test_rgba_is_still_rejected_as_a_color_format(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgba",
            "backgroundColor": "rgb(255 255 255)",
            "foregroundColor": "rgba(255, 0, 0, 0.5)",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"].startswith("Invalid colorFormat: rgba.")


def test_rgba_values_keeps_its_name_shape_and_precision(post_colors):
    response = post_colors("#dcdcdc", background="#000000")

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert "rgbaValues" in result
    assert result["rgbaValues"] == {"r": 255, "g": 255, "b": 255, "a": 0.862745}
    assert "translucentValues" not in result


def test_already_translucent_input_is_echoed_verbatim_under_the_new_key(client):
    submitted = "rgba(255, 0, 0, 0.5)"

    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "rgb",
            "backgroundColor": "rgb(0 0 0)",
            "foregroundColor": submitted,
        },
    )

    assert response.status_code == 200, response.get_json()

    result = response.get_json()["results"][0]
    assert result["translucent"] == submitted
    assert result["original"] == submitted
    assert "rgba" not in result
