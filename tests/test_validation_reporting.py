import json
import os

import pytest

ERROR_BASELINE_PATH = os.path.join(
    os.path.dirname(__file__), "error_baseline_78e4b29.json"
)


def load_error_baseline():
    with open(ERROR_BASELINE_PATH) as handle:
        baseline = json.load(handle)
    return baseline


def send(client, case):
    raw = case.get("raw")
    if raw is not None:
        return client.post(
            "/api/colors/", data=raw["data"], content_type=raw["content_type"]
        )
    return client.post("/api/colors/", json=case["body"])


def post(client, body):
    return client.post("/api/colors/", json=body)


def named(background, foregrounds):
    return {
        "colorFormat": "named",
        "backgroundColor": background,
        "foregroundColor": foregrounds,
    }


@pytest.mark.parametrize(
    "case", load_error_baseline(), ids=[c["name"] for c in load_error_baseline()]
)
def test_error_prose_is_byte_identical_to_main(client, case):
    response = send(client, case)

    assert response.status_code == case["status"]
    assert response.get_json()["error"] == case["error"]
    assert response.get_json()["status"] == "error"


def test_every_invalid_foreground_is_reported_in_one_response(client):
    response = post(client, named("white", ["red", "burgundy", "blue", "octarine"]))

    assert response.status_code == 400

    body = response.get_json()
    assert body["error"] == (
        'foregroundColor at index 1: "burgundy" is not a CSS color name.'
    )

    errors = body["errors"]
    assert [entry["index"] for entry in errors] == [1, 3]
    assert [entry["value"] for entry in errors] == ["burgundy", "octarine"]
    assert all(entry["field"] == "foregroundColor" for entry in errors)


def test_background_and_foreground_failures_appear_together(client):
    response = post(client, named("burgundy", ["red", "octarine", "mauveish"]))

    assert response.status_code == 400

    body = response.get_json()
    assert body["error"] == ('backgroundColor: "burgundy" is not a CSS color name.')

    errors = body["errors"]
    assert [entry["field"] for entry in errors] == [
        "backgroundColor",
        "foregroundColor",
        "foregroundColor",
    ]
    assert [entry["value"] for entry in errors] == ["burgundy", "octarine", "mauveish"]
    assert "index" not in errors[0]
    assert [entry["index"] for entry in errors[1:]] == [1, 2]


def test_background_mismatch_is_reported_alongside_foreground_failures(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "white",
            "foregroundColor": ["#ff0000", "banana"],
        },
    )

    assert response.status_code == 400

    body = response.get_json()
    assert body["error"] == ('backgroundColor: Expected a hex color, got "white".')

    errors = body["errors"]
    assert len(errors) == 2
    assert errors[0]["field"] == "backgroundColor"
    assert errors[1]["field"] == "foregroundColor"
    assert errors[1]["index"] == 1


def test_errors_carry_ids_when_supplied(client):
    response = post(
        client,
        named(
            "white",
            [
                {"id": "a1", "value": "red"},
                {"id": "b2", "value": "burgundy"},
                {"id": "c3", "value": "octarine"},
            ],
        ),
    )

    assert response.status_code == 400

    errors = response.get_json()["errors"]
    assert [entry["id"] for entry in errors] == ["b2", "c3"]
    assert [entry["index"] for entry in errors] == [1, 2]


def test_errors_omit_id_when_none_was_supplied(client):
    response = post(client, named("white", ["red", "burgundy"]))

    assert response.status_code == 400

    errors = response.get_json()["errors"]
    assert len(errors) == 1
    assert "id" not in errors[0]


def test_errors_omit_id_for_an_entry_that_supplied_none(client):
    response = post(
        client,
        named("white", [{"value": "burgundy"}, {"id": "c3", "value": "octarine"}]),
    )

    assert response.status_code == 400

    errors = response.get_json()["errors"]
    assert len(errors) == 2
    assert "id" not in errors[0]
    assert errors[1]["id"] == "c3"


def test_message_carries_no_positional_clause_while_error_does(client):
    response = post(client, named("white", ["red", "burgundy"]))

    assert response.status_code == 400

    body = response.get_json()
    assert "at index 1" in body["error"]

    message = body["errors"][0]["message"]
    assert message == '"burgundy" is not a CSS color name.'
    assert "index" not in message


def test_mismatch_message_carries_no_positional_clause(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": ["#ff0000", "hsl(0 100% 50%)"],
        },
    )

    assert response.status_code == 400

    body = response.get_json()
    assert body["error"] == (
        'foregroundColor at index 1: Expected a hex color, got "hsl(0 100% 50%)".'
    )
    assert body["errors"][0]["message"] == (
        'Expected a hex color, got "hsl(0 100% 50%)".'
    )
    assert "index" not in body["errors"][0]["message"]


def test_every_errors_entry_has_the_specified_shape(client):
    response = post(
        client,
        named("burgundy", [{"id": "a1", "value": "octarine"}]),
    )

    assert response.status_code == 400

    allowed = {"field", "id", "index", "value", "message", "channel", "reason"}
    fields = {"colorFormat", "backgroundColor", "foregroundColor", "body"}

    for entry in response.get_json()["errors"]:
        assert set(entry) <= allowed
        assert entry["field"] in fields
        assert isinstance(entry["message"], str)
        assert entry["message"]


SHORT_CIRCUIT_CASES = [
    "non-json-ct",
    "bad-json",
    "empty-obj",
    "not-obj",
    "no-bg",
    "no-fg",
    "no-fmt",
    "bad-fmt",
    "mixed-shape",
    "dup-id",
    "blank-id",
    "missing-value",
    "nonstr-value",
]


@pytest.mark.parametrize(
    "case",
    [c for c in load_error_baseline() if c["name"] in SHORT_CIRCUIT_CASES],
    ids=[c["name"] for c in load_error_baseline() if c["name"] in SHORT_CIRCUIT_CASES],
)
def test_short_circuit_cases_report_a_single_entry(client, case):
    response = send(client, case)

    assert response.status_code == 400
    assert len(response.get_json()["errors"]) == 1


def test_errors_first_entry_always_matches_error(client):
    for case in load_error_baseline():
        response = send(client, case)
        body = response.get_json()

        assert body["error"] == case["error"]
        assert body["errors"]
        assert body["errors"][0]["field"] in {
            "colorFormat",
            "backgroundColor",
            "foregroundColor",
            "body",
        }


def test_a_valid_request_has_no_errors_key(client):
    response = post(
        client,
        {
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": ["#ff0000", "#00ff00"],
        },
    )

    assert response.status_code == 200, response.get_json()
    assert "errors" not in response.get_json()
    assert "error" not in response.get_json()
