import pytest

import src.app

SECRET_DETAIL = (
    "/opt/render/project/src/src/parsers.py line 282 name 'color' is not defined"
)

LEAKY_FRAGMENTS = [
    SECRET_DETAIL,
    "/opt/render",
    "parsers.py",
    "line 282",
    "name 'color' is not defined",
    "RuntimeError",
    "Traceback",
]

VALID_REQUEST = {
    "colorFormat": "hex",
    "backgroundColor": "#ffffff",
    "foregroundColor": "#ff0000",
}


@pytest.fixture
def failing_calculation(monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError(SECRET_DETAIL)

    monkeypatch.setattr(src.app, "calculate_transparent_colors", explode)


@pytest.fixture
def captured_exceptions(monkeypatch):
    captured = []
    monkeypatch.setattr(
        src.app.sentry_sdk, "capture_exception", lambda exc: captured.append(exc)
    )
    return captured


def test_unexpected_failure_still_returns_500(client, failing_calculation):
    response = client.post("/api/colors/", json=VALID_REQUEST)

    assert response.status_code == 500


def test_unexpected_failure_leaks_no_exception_detail(client, failing_calculation):
    response = client.post("/api/colors/", json=VALID_REQUEST)

    body = response.get_data(as_text=True)
    for fragment in LEAKY_FRAGMENTS:
        assert fragment not in body, f"response leaked {fragment!r}: {body}"


def test_unexpected_failure_returns_a_generic_body(client, failing_calculation):
    response = client.post("/api/colors/", json=VALID_REQUEST)

    assert response.get_json() == {
        "error": "Internal server error",
        "status": "error",
    }


def test_unexpected_failure_is_reported_to_sentry(
    client, failing_calculation, captured_exceptions
):
    response = client.post("/api/colors/", json=VALID_REQUEST)

    assert response.status_code == 500
    assert len(captured_exceptions) == 1

    reported = captured_exceptions[0]
    assert isinstance(reported, RuntimeError)
    assert str(reported) == SECRET_DETAIL


def test_validation_errors_keep_their_specific_messages(client):
    response = client.post(
        "/api/colors/",
        json={
            "colorFormat": "hex",
            "backgroundColor": "#ffffff",
            "foregroundColor": "banana",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        'foregroundColor at index 0: Expected a hex color, got "banana".'
    )


def test_successful_requests_are_unaffected(client):
    response = client.post("/api/colors/", json=VALID_REQUEST)

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "#ff0000"
