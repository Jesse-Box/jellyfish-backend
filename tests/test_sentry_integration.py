"""How the service is wired to Sentry, and what it does and does not send.

Two properties are easy to break without noticing and neither had a guard: the
options staying free of deprecated keys, and one request producing one
transaction on one trace.
"""

import json
import warnings

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from src.app import SENTRY_OPTIONS, jellyfish

DEPRECATED_OPTIONS = ("send_default_pii", "profiles_sample_rate", "profiles_sampler")

TEST_DSN = "https://abc@o1.ingest.us.sentry.io/1"


class CapturingTransport(Transport):
    def __init__(self):
        super().__init__()
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)

    def items(self, item_type):
        return [
            item.payload.json
            for envelope in self.envelopes
            for item in envelope.items
            if item.type == item_type
        ]

    def rendered(self):
        return json.dumps(
            [
                item.payload.json
                for envelope in self.envelopes
                for item in envelope.items
                if item.payload.json is not None
            ]
        )


@pytest.fixture
def sent(silence_sentry):
    """Everything the service would send Sentry, under its own configuration."""
    transport = CapturingTransport()
    sentry_sdk.init(**{**SENTRY_OPTIONS, "dsn": TEST_DSN, "transport": transport})
    jellyfish.config.update(TESTING=True)
    client = jellyfish.test_client()

    def request(**kwargs):
        response = client.post(
            "/api/colors/",
            json={
                "colorFormat": "hex",
                "backgroundColor": "#ffffff",
                "foregroundColor": ["#808080", "#336699"],
            },
            **kwargs,
        )
        sentry_sdk.flush()
        return response, transport

    return request


def test_the_configured_options_raise_no_deprecation_warnings():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        sentry_sdk.init(**{**SENTRY_OPTIONS, "dsn": None})

    deprecations = [
        str(warning.message)
        for warning in caught
        if issubclass(warning.category, DeprecationWarning)
    ]
    assert deprecations == []


@pytest.mark.parametrize("option", DEPRECATED_OPTIONS, ids=DEPRECATED_OPTIONS)
def test_no_deprecated_option_is_configured(option):
    assert option not in SENTRY_OPTIONS


def test_profiling_is_continuous_and_needs_no_manual_calls():
    """Transaction-based profiling never sampled a request short enough to matter."""
    assert SENTRY_OPTIONS["profile_session_sample_rate"] > 0
    assert SENTRY_OPTIONS["profile_lifecycle"] == "trace"


def test_one_request_is_one_transaction_on_one_trace(sent):
    """A manual transaction inside the request used to fork a second trace."""
    response, transport = sent()

    assert response.status_code == 200, response.get_json()

    transactions = transport.items("transaction")
    assert len(transactions) == 1, [t["transaction"] for t in transactions]
    assert transactions[0]["transaction"] == "process_colors"
    assert len({t["contexts"]["trace"]["trace_id"] for t in transactions}) == 1


def test_the_metrics_share_the_requests_trace(sent):
    response, transport = sent()

    assert response.status_code == 200, response.get_json()

    traces = {
        transaction["contexts"]["trace"]["trace_id"]
        for transaction in transport.items("transaction")
    }
    traces.update(
        metric["trace_id"]
        for payload in transport.items("trace_metric")
        for metric in payload["items"]
    )
    assert len(traces) == 1, traces


def test_the_request_body_never_reaches_sentry(sent):
    """The submitted colours are the caller's content."""
    response, transport = sent()

    assert response.status_code == 200, response.get_json()

    for transaction in transport.items("transaction"):
        assert "data" not in transaction.get("request", {}), transaction["request"]

    rendered = transport.rendered()
    for colour in ("#808080", "#336699", "foregroundColor"):
        assert colour not in rendered, colour


def test_a_callers_address_is_filtered_out_of_the_headers(sent):
    response, transport = sent(
        headers={"X-Forwarded-For": "203.0.113.5", "X-Real-IP": "203.0.113.5"}
    )

    assert response.status_code == 200, response.get_json()
    assert "203.0.113.5" not in transport.rendered()

    headers = transport.items("transaction")[0]["request"]["headers"]
    assert headers["X-Forwarded-For"] == "[Filtered]", headers


def test_no_cookie_reaches_sentry(sent):
    response, transport = sent(headers={"Cookie": "session=abc123"})

    assert response.status_code == 200, response.get_json()
    assert "abc123" not in transport.rendered()


def test_no_user_identity_is_attached(sent):
    response, transport = sent()

    assert response.status_code == 200, response.get_json()

    for transaction in transport.items("transaction"):
        assert not transaction.get("user"), transaction.get("user")
