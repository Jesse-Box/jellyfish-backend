"""What the route reports to Sentry about its own accuracy.

The metrics answer two questions in production: what share of the colours we
hand back compose to the colour that was asked for, and how far the ones that
miss actually land. One error reading per colour, so the percentiles describe
the colours the service returns rather than one summary per request.
"""

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

import src.app
from src.colors import ForegroundEntry, calculate_transparent_colors, composite_errors

SOLVED = "color.solved"
EXACT = "color.exact"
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
                if item.type == "trace_metric":
                    found.extend(item.payload.json["items"])
        return found


@pytest.fixture
def emitted(silence_sentry):
    """Every metric point the route put on the wire, grouped by name."""
    transport = CapturingTransport()
    sentry_sdk.init(
        dsn="https://abc@o1.ingest.us.sentry.io/1",
        transport=transport,
        traces_sample_rate=1.0,
    )

    def read():
        sentry_sdk.flush()
        grouped = {}
        for metric in transport.metrics():
            grouped.setdefault(metric["name"], []).append(metric)
        return grouped

    return read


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


def values(metrics, name):
    return [metric["value"] for metric in metrics.get(name, [])]


def test_a_solved_request_reports_its_accuracy(post, emitted):
    response = post(["#808080", "#336699"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    assert values(metrics, SOLVED) == [2]
    assert values(metrics, EXACT) == [2]
    assert metrics[SOLVED][0]["type"] == "counter"
    assert metrics[EXACT][0]["type"] == "counter"
    assert metrics[COMPOSITE_ERROR][0]["type"] == "distribution"


def test_one_error_reading_is_reported_per_colour(post, emitted):
    """Percentiles have to describe colours, not requests."""
    response = post(["#808080", "#336699", "#3b82f6", "#102030"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    assert len(values(metrics, COMPOSITE_ERROR)) == 4
    assert values(metrics, SOLVED) == [4]


def test_exact_counts_only_the_colours_that_came_back_faithful(
    post, emitted, monkeypatch
):
    monkeypatch.setattr(src.app, "composite_errors", lambda *_: [0, 1, 0, 2, 0])

    response = post(["#808080", "#336699", "#3b82f6", "#102030", "#405060"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    assert values(metrics, SOLVED) == [5]
    assert values(metrics, EXACT) == [3]
    assert sorted(values(metrics, COMPOSITE_ERROR)) == [0, 0, 0, 1, 2]


def test_the_accuracy_rate_is_readable_from_the_two_counters(post, emitted):
    response = post(["#808080", "#336699", "#3b82f6"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    solved = sum(values(metrics, SOLVED))
    exact = sum(values(metrics, EXACT))
    assert solved > 0
    assert 0 <= exact <= solved
    assert exact / solved == 1.0


def test_every_point_names_the_declared_format(post, emitted):
    response = post(
        "rgb(128 128 128)", background="rgb(255 255 255)", color_format="rgb"
    )

    assert response.status_code == 200, response.get_json()

    for points in emitted().values():
        for metric in points:
            assert metric["attributes"]["color_format"]["value"] == "rgb", metric


def test_an_echoed_colour_is_not_counted_as_solved(post, emitted):
    """A foreground that already carries opacity has no solution to judge."""
    response = post(["#808080", "#3b82f680"])

    assert response.status_code == 200, response.get_json()

    metrics = emitted()
    assert values(metrics, SOLVED) == [1]
    assert len(values(metrics, COMPOSITE_ERROR)) == 1


def test_a_wholly_echoed_request_reports_nothing(post, emitted):
    response = post("#3b82f680")

    assert response.status_code == 200, response.get_json()
    assert emitted() == {}


def test_a_rejected_request_reports_nothing(post, emitted):
    response = post("banana")

    assert response.status_code == 400
    assert emitted() == {}


def test_the_metrics_carry_no_colour_the_caller_sent(post, emitted):
    """Only the numbers and the declared format belong on a metric.

    Scoped to the metrics: the Flask integration already attaches the request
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
    "foreground, expected",
    [
        (["#808080"], 1),
        (["#808080", "#336699"], 2),
        (["#3b82f680"], 0),
        (["#808080", "#3b82f680"], 1),
        ([], 0),
    ],
    ids=["one", "two", "echoed", "mixed", "empty"],
)
def test_composite_errors_reports_one_number_per_solved_colour(foreground, expected):
    entries = [ForegroundEntry(value) for value in foreground]
    results = calculate_transparent_colors(entries, "#ffffff")

    assert len(composite_errors(entries, results, "#ffffff")) == expected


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
