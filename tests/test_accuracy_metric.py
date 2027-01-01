"""What the route reports to Sentry about its own accuracy.

The metric answers one question in production: did the colour we handed back
compose to the colour that was asked for? Anything other than zero means a
caller was given a colour that renders wrong.
"""

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

import src.app
from src.colors import ForegroundEntry, calculate_transparent_colors, composite_errors

SOLVED = "color.solved"
COMPOSITE_ERROR = "color.composite_error"


class CapturingTransport(Transport):
    def __init__(self):
        super().__init__()
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)

    def metrics(self):
        found = []
        for envelope in self.envelopes:
            for item in envelope.items:
                if item.type != "trace_metric":
                    continue
                found.extend(item.payload.json["items"])
        return found


@pytest.fixture
def emitted(silence_sentry, monkeypatch):
    """Metrics the route actually put on the wire, by name."""
    transport = CapturingTransport()
    sentry_sdk.init(
        dsn="https://abc@o1.ingest.us.sentry.io/1",
        transport=transport,
        traces_sample_rate=1.0,
    )

    def read():
        sentry_sdk.flush()
        return {metric["name"]: metric for metric in transport.metrics()}

    yield read


@pytest.fixture
def post(client):
    def _post(foreground, background="#ffffff", color_format="hex"):
        return client.post(
            "/api/colors/",
            json={
                "colorFormat": color_format,
                "backgroundColor": background,
                "foregroundColor": foreground,
            },
        )

    return _post


def test_a_solved_request_reports_its_accuracy(post, emitted):
    response = post(["#808080", "#336699"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    assert SOLVED in metrics, metrics
    assert COMPOSITE_ERROR in metrics, metrics
    assert metrics[SOLVED]["value"] == 2
    assert metrics[SOLVED]["type"] == "counter"
    assert metrics[COMPOSITE_ERROR]["type"] == "distribution"


def test_the_metric_names_the_declared_format(post, emitted):
    response = post(
        "rgb(128 128 128)", background="rgb(255 255 255)", color_format="rgb"
    )

    assert response.status_code == 200, response.get_json()

    attributes = emitted()[SOLVED]["attributes"]
    assert attributes["color_format"]["value"] == "rgb"


def test_an_echoed_colour_is_not_counted_as_solved(post, emitted):
    """A foreground that already carries opacity has no solution to judge."""
    response = post(["#808080", "#3b82f680"])

    assert response.status_code == 200, response.get_json()
    assert emitted()[SOLVED]["value"] == 1


def test_a_wholly_echoed_request_reports_nothing(post, emitted):
    response = post("#3b82f680")

    assert response.status_code == 200, response.get_json()
    assert emitted() == {}


def test_a_rejected_request_reports_nothing(post, emitted):
    response = post("banana")

    assert response.status_code == 400
    assert emitted() == {}


def test_the_worst_error_in_the_request_is_the_one_reported(post, emitted, monkeypatch):
    monkeypatch.setattr(src.app, "composite_errors", lambda *_: [0, 3, 1])

    response = post(["#808080", "#336699", "#102030"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    assert metrics[COMPOSITE_ERROR]["value"] == 3
    assert metrics[SOLVED]["value"] == 3


def test_the_metric_carries_no_colour_the_caller_sent(post, emitted):
    """Only the numbers and the declared format belong on the metric.

    Scoped to the metric: the Flask integration already attaches the request
    body to the transaction, which this does not change either way.
    """
    response = post(["#808080", "#336699"], background="#ffffff")

    assert response.status_code == 200, response.get_json()

    rendered = repr(emitted())
    for secret in ("#808080", "#336699", "#ffffff", "808080", "336699"):
        assert secret not in rendered, rendered


def test_a_broken_metric_never_breaks_the_response(post, emitted, monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("metrics backend is down")

    monkeypatch.setattr(sentry_sdk.metrics, "count", explode)
    captured = []
    monkeypatch.setattr(
        src.app.sentry_sdk, "capture_exception", lambda error: captured.append(error)
    )

    response = post(["#808080", "#336699"])

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["results"][0]["original"] == "#808080"
    assert len(captured) == 1
    assert isinstance(captured[0], RuntimeError)


@pytest.mark.parametrize(
    "foreground, background, expected",
    [
        (["#808080"], "#ffffff", 1),
        (["#808080", "#336699"], "#ffffff", 2),
        (["#3b82f680"], "#ffffff", 0),
        (["#808080", "#3b82f680"], "#ffffff", 1),
        ([], "#ffffff", 0),
    ],
    ids=["one", "two", "echoed", "mixed", "empty"],
)
def test_composite_errors_reports_one_number_per_solved_colour(
    foreground, background, expected
):
    entries = [ForegroundEntry(value) for value in foreground]
    results = calculate_transparent_colors(entries, background)

    assert len(composite_errors(entries, results, background)) == expected


def test_composite_errors_is_zero_when_the_colour_is_reproduced():
    entries = [ForegroundEntry("#808080"), ForegroundEntry("#336699")]
    results = calculate_transparent_colors(entries, "#ffffff")

    assert composite_errors(entries, results, "#ffffff") == [0, 0]


def test_composite_errors_counts_the_channel_distance():
    """A result that composites one channel away must not read as exact."""
    entries = [ForegroundEntry("#808080")]
    results = calculate_transparent_colors(entries, "#ffffff")
    results[0]["translucent"] = "#00000080"

    assert composite_errors(entries, results, "#ffffff") == [1]
