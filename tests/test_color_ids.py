import json
import os

import pytest

BASELINE_PATH = os.path.join(os.path.dirname(__file__), "baseline_results_b44312e.json")

WHITE = "#ffffff"


def post(client, foreground, background=WHITE, color_format="hex"):
    return client.post(
        "/api/colors/",
        json={
            "colorFormat": color_format,
            "backgroundColor": background,
            "foregroundColor": foreground,
        },
    )


def results_of(response):
    return response.get_json()["results"]


def test_scalar_string_still_works(client):
    response = post(client, "#ff0000")

    assert response.status_code == 200, response.get_json()

    results = results_of(response)
    assert len(results) == 1
    assert results[0]["original"] == "#ff0000"
    assert "id" not in results[0]


def test_list_of_strings_still_works(client):
    response = post(client, ["#ff0000", "#00ff00"])

    assert response.status_code == 200, response.get_json()

    results = results_of(response)
    assert [result["original"] for result in results] == ["#ff0000", "#00ff00"]
    assert all("id" not in result for result in results)


def test_list_of_objects_is_accepted(client):
    response = post(client, [{"id": "a1", "value": "#ff0000"}])

    assert response.status_code == 200, response.get_json()

    results = results_of(response)
    assert len(results) == 1
    assert results[0]["id"] == "a1"
    assert results[0]["original"] == "#ff0000"


def test_object_shape_keeps_every_existing_field(client):
    with_id = results_of(post(client, [{"id": "a1", "value": "#808080"}]))[0]
    without_id = results_of(post(client, "#808080"))[0]

    assert with_id["original"] == without_id["original"]
    assert with_id["translucent"] == without_id["translucent"]
    assert with_id["rgbaValues"] == without_id["rgbaValues"]
    assert set(with_id) - set(without_id) == {"id"}


def test_an_object_without_an_id_gets_no_id_key(client):
    response = post(client, [{"value": "#ff0000"}])

    assert response.status_code == 200, response.get_json()
    assert "id" not in results_of(response)[0]


def test_ids_follow_their_own_colour_not_their_position(client):
    entries = [
        {"id": "zulu", "value": "#ff0000"},
        {"id": "alpha", "value": "#00ff00"},
        {"id": "mike", "value": "#0000ff"},
    ]
    expected_colour_for_id = {"zulu": "#ff0000", "alpha": "#00ff00", "mike": "#0000ff"}

    response = post(client, entries)

    assert response.status_code == 200, response.get_json()

    results = results_of(response)
    assert len(results) == len(entries)

    for result in results:
        assert result["id"] in expected_colour_for_id
        assert result["original"] == expected_colour_for_id[result["id"]]

    assert [result["id"] for result in results] == ["zulu", "alpha", "mike"]
    assert [result["original"] for result in results] == [
        "#ff0000",
        "#00ff00",
        "#0000ff",
    ]


def test_ids_correlate_when_the_same_colour_appears_twice(client):
    entries = [
        {"id": "second-red", "value": "#ff0000"},
        {"id": "blue", "value": "#0000ff"},
        {"id": "first-red", "value": "#ff0000"},
    ]

    response = post(client, entries)

    assert response.status_code == 200, response.get_json()

    results = results_of(response)
    assert [result["id"] for result in results] == [
        "second-red",
        "blue",
        "first-red",
    ]
    assert [result["original"] for result in results] == [
        "#ff0000",
        "#0000ff",
        "#ff0000",
    ]


def test_ids_are_echoed_verbatim(client):
    identifier = "  A1-b2_c3:d4  ".strip()

    response = post(client, [{"id": identifier, "value": "#ff0000"}])

    assert response.status_code == 200, response.get_json()
    assert results_of(response)[0]["id"] == identifier


def test_mixing_strings_and_objects_is_rejected(client):
    response = post(client, ["#ff0000", {"id": "a1", "value": "#00ff00"}])

    assert response.status_code == 400
    assert response.get_json()["status"] == "error"


def test_mixing_objects_and_strings_is_rejected(client):
    response = post(client, [{"id": "a1", "value": "#00ff00"}, "#ff0000"])

    assert response.status_code == 400


def test_duplicate_ids_are_rejected(client):
    response = post(
        client,
        [{"id": "a1", "value": "#ff0000"}, {"id": "a1", "value": "#00ff00"}],
    )

    assert response.status_code == 400
    assert "Duplicate" in response.get_json()["error"]


@pytest.mark.parametrize(
    "identifier",
    ["", "   ", "\t", "\n"],
    ids=["empty", "spaces", "tab", "newline"],
)
def test_blank_ids_are_rejected(client, identifier):
    response = post(client, [{"id": identifier, "value": "#ff0000"}])

    assert response.status_code == 400


@pytest.mark.parametrize(
    "identifier",
    [1, 1.5, True, None, ["a1"], {"a": 1}],
    ids=["int", "float", "bool", "null", "list", "object"],
)
def test_non_string_ids_are_rejected(client, identifier):
    response = post(client, [{"id": identifier, "value": "#ff0000"}])

    assert response.status_code == 400


def test_object_missing_value_is_rejected(client):
    response = post(client, [{"id": "a1"}])

    assert response.status_code == 400


def test_object_with_non_string_value_is_rejected(client):
    response = post(client, [{"id": "a1", "value": 255}])

    assert response.status_code == 400


def test_shape_is_rejected_before_colour_validity(client):
    response = post(
        client,
        [{"id": "a1", "value": "banana"}, "#ff0000"],
    )

    assert response.status_code == 400
    assert "banana" not in response.get_json()["error"]


def test_invalid_colour_in_object_shape_still_reports_its_value(client):
    response = post(client, [{"id": "a1", "value": "banana"}])

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'foregroundColor at index 0: Expected a hex color, got "banana".'
    )


def test_ids_work_with_named_colours(client):
    response = post(
        client,
        [{"id": "x", "value": "rebeccapurple"}, {"id": "y", "value": "cornflowerblue"}],
        background="white",
        color_format="named",
    )

    assert response.status_code == 200, response.get_json()

    results = results_of(response)
    assert [result["id"] for result in results] == ["x", "y"]
    assert [result["original"] for result in results] == [
        "rebeccapurple",
        "cornflowerblue",
    ]


def test_baseline_still_matches_for_requests_without_ids(client):
    with open(BASELINE_PATH) as handle:
        baseline = json.load(handle)

    assert baseline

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
        assert all("id" not in result for result in results_of(response))
