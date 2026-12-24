import pytest

from src.parsers import (
    COLOR_FORMAT_EXAMPLES,
    COLOR_FORMAT_LABELS,
    COLOR_FORMATS,
    detect_format,
    is_valid_color,
    normalize_format,
)


def get_formats(client):
    return client.get("/api/formats/")


def test_endpoint_returns_every_format_in_enum_order(client):
    response = get_formats(client)

    assert response.status_code == 200

    payload = response.get_json()
    assert payload["status"] == "success"
    assert [entry["name"] for entry in payload["formats"]] == list(COLOR_FORMATS)


def test_entries_carry_exactly_name_label_and_example(client):
    payload = get_formats(client).get_json()

    for entry in payload["formats"]:
        assert set(entry) == {"name", "label", "example"}


def test_rgba_is_absent(client):
    payload = get_formats(client).get_json()

    assert "rgba" not in [entry["name"] for entry in payload["formats"]]
    assert "rgba" not in COLOR_FORMAT_LABELS
    assert "rgba" not in COLOR_FORMAT_EXAMPLES


@pytest.mark.parametrize("color_format", list(COLOR_FORMATS), ids=list(COLOR_FORMATS))
def test_every_member_has_a_label_and_an_example(color_format):
    assert COLOR_FORMAT_LABELS[color_format]
    assert COLOR_FORMAT_EXAMPLES[color_format]


@pytest.mark.parametrize("color_format", list(COLOR_FORMATS), ids=list(COLOR_FORMATS))
def test_every_example_validates_and_detects_back_to_its_own_format(color_format):
    example = COLOR_FORMAT_EXAMPLES[color_format]

    assert is_valid_color(example)
    assert normalize_format(detect_format(example)) == color_format


@pytest.mark.parametrize("color_format", list(COLOR_FORMATS), ids=list(COLOR_FORMATS))
def test_every_example_is_accepted_by_the_colors_endpoint(client, color_format):
    example = COLOR_FORMAT_EXAMPLES[color_format]

    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": color_format,
            "backgroundColor": example,
            "foregroundColor": example,
        },
    )

    assert response.status_code == 200, response.get_json()


def test_served_examples_match_the_table(client):
    payload = get_formats(client).get_json()

    for entry in payload["formats"]:
        assert entry["example"] == COLOR_FORMAT_EXAMPLES[entry["name"]]
        assert entry["label"] == COLOR_FORMAT_LABELS[entry["name"]]


def test_labels_are_the_backends_capitalisation(client):
    payload = get_formats(client).get_json()
    labels = {entry["name"]: entry["label"] for entry in payload["formats"]}

    assert labels["oklch"] == "OKLCH"
    assert labels["oklab"] == "OKLab"
    assert labels["rgb"] == "RGB"


def test_trailing_slash_is_optional(client):
    response = client.get("/api/formats")

    assert response.status_code == 200
    assert response.get_json() == get_formats(client).get_json()


def test_response_carries_caching_headers(client):
    response = get_formats(client)

    assert response.headers["Cache-Control"] == "public, max-age=0, must-revalidate"
    assert response.headers["ETag"]


def test_matching_etag_revalidates_without_a_body(client):
    etag = get_formats(client).headers["ETag"]

    response = client.get("/api/formats/", headers={"If-None-Match": etag})

    assert response.status_code == 304
    assert not response.get_data()


def test_etag_is_stable_across_requests(client):
    assert get_formats(client).headers["ETag"] == get_formats(client).headers["ETag"]


def test_post_is_not_allowed(client):
    assert client.post("/api/formats/").status_code == 405


def test_colors_endpoint_is_untouched(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": "#808080",
        },
    )

    assert response.status_code == 200
    assert response.get_json()["results"][0]["original"] == "#808080"
    assert "formats" not in response.get_json()
