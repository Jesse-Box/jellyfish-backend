"""How the service is wired to Sentry, and what it does and does not send.

One request must produce one transaction on one trace. A manual transaction
opened inside the request used to fork a second, unrelated one, and nothing
guarded against it.
"""

import json

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from src.app import SENTRY_OPTIONS, jellyfish

DEPRECATED_OPTIONS = ("profiles_sample_rate", "profiles_sampler")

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
