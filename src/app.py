from typing import Any

import sentry_sdk
from flask import Flask, Response, jsonify, request
from flask_cors import CORS

from .colors import (
    ColorResult,
    ForegroundEntry,
    calculate_transparent_colors,
    composite_errors,
    foreground_entries,
)
from .parsers import describe_formats
from .validation import (
    Finding,
    foreground_items,
    validate_background,
    validate_foreground_list,
    validate_request,
)

# Values under a key matching one of these are replaced with [Filtered]. Sentry
# scrubs its own sensitive list on top; these are the terms that carry a caller's
# address, which the built-in list leaves alone.
_ADDRESS_TERMS = ["forwarded", "-ip", "remote-", "via", "-user"]

# data_collection opts into each category separately and defaults to collecting
# more than this service wants, so every category is named rather than left out.
_DATA_COLLECTION: dict[str, Any] = {
    "user_info": False,
    "http_bodies": [],
    "cookies": {"mode": "denylist", "terms": _ADDRESS_TERMS},
    "http_headers": {"request": {"mode": "denylist", "terms": _ADDRESS_TERMS}},
    "url_query_params": {"mode": "denylist", "terms": _ADDRESS_TERMS},
    "gen_ai": {"inputs": False, "outputs": False},
    "graphql": {"document": False, "variables": False},
    "database_query_data": False,
    "queues": False,
}

SENTRY_OPTIONS: dict[str, Any] = {
    "dsn": "https://5a289d9c36119a97d6c4b2a0c687aa5d@o925438.ingest.us.sentry.io/4509869299073024",
    "data_collection": _DATA_COLLECTION,
    "traces_sample_rate": 1.0,
    # Profiles run while a span is open and arrive as their own chunks, so a
    # request too short to sample inside its own transaction still lands in one.
    "profile_session_sample_rate": 1.0,
    "profile_lifecycle": "trace",
}

sentry_sdk.init(**SENTRY_OPTIONS)

# Create Flask app
jellyfish = Flask("jellyfish")


CORS(jellyfish)


@jellyfish.route("/")
def get_data() -> Response:
    return jsonify({"message": "Jellyfish Backend", "status": "success"})


@jellyfish.route("/api/formats/", methods=["GET"], strict_slashes=False)
def get_formats() -> Response:
    response = jsonify({"formats": describe_formats(), "status": "success"})
    response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
    response.add_etag()
    response.make_conditional(request)
    return response


def _error_response(findings: list[Finding]) -> tuple[Response, int]:
    return jsonify(
        {
            "error": findings[0].prose,
            "errors": [finding.error for finding in findings],
            "status": "error",
        }
    ), 400


def _record_accuracy(
    entries: list[ForegroundEntry],
    results: list[ColorResult],
    background_color: str,
    color_format: str,
) -> None:
    """Report how faithfully the response reproduced the colours it was asked for.

    One error reading per colour, so the percentiles describe the colours the
    service returns rather than one summary per request, and a solved/exact
    pair so the share that came back faithful can be read as a rate. The
    metrics carry the numbers and the declared format, not the colours.
    """
    try:
        distances = composite_errors(entries, results, background_color)
        if not distances:
            return

        attributes = {"color_format": color_format}
        sentry_sdk.metrics.count("color.solved", len(distances), attributes=attributes)
        sentry_sdk.metrics.count(
            "color.exact",
            sum(1 for distance in distances if distance == 0),
            attributes=attributes,
        )

        for distance in distances:
            sentry_sdk.metrics.distribution(
                "color.composite_error", distance, attributes=attributes
            )
    except Exception as failure:  # noqa: BLE001 - telemetry must not fail the request
        sentry_sdk.capture_exception(failure)


@jellyfish.route("/api/colors/", methods=["POST"], strict_slashes=False)
def process_colors() -> Response | tuple[Response, int]:
    """
    Process foreground and background colors to calculate transparent RGBA values.

    Expected JSON payload:
    {
        "backgroundColor": "#ffffff",
        "colorFormat": "hex",
        "foregroundColor": one of
            "#ff0000"
            ["#ff0000", "#00ff00"]
            [{"id": "a1", "value": "#ff0000"}, {"id": "b2", "value": "#00ff00"}]
    }

    Returns:
    {
        "backgroundColor": "#ffffff",
        "results": [
            {
                "original": "#ff0000",
                "translucent": "#ff0000",
                "rgbaValues": {"r": 255, "g": 0, "b": 0, "a": 1},
                "id": "a1"
            }
        ],
        "status": "success"
    }

    On failure, 400 with `error` carrying the first failure as prose and
    `errors` carrying every failure found:
    {
        "error": "Invalid foregroundColor format at index 1: burgundy",
        "errors": [
            {
                "field": "foregroundColor",
                "id": "b2",
                "index": 1,
                "value": "burgundy",
                "message": "Invalid foregroundColor format: burgundy"
            }
        ],
        "status": "error"
    }
    """
    try:
        # Anything that makes the colours unjudgeable stops here
        findings = validate_request(request)
        if findings:
            return _error_response(findings)

        payload = request.get_json()
        foreground_color = payload.get("foregroundColor")
        background_color = payload.get("backgroundColor")
        color_format = payload.get("colorFormat")

        # Background and foreground failures are reported together
        findings = validate_background(background_color, color_format)
        findings += validate_foreground_list(
            foreground_items(foreground_color), color_format
        )
        if findings:
            return _error_response(findings)

        # Calculate transparent colors
        entries = foreground_entries(foreground_color)
        results = calculate_transparent_colors(entries, background_color)

        _record_accuracy(entries, results, background_color, color_format)

        return jsonify(
            {
                "backgroundColor": background_color,
                "results": results,
                "status": "success",
            }
        )

    except Exception as e:  # noqa: BLE001 - last resort; detail goes to Sentry, not the caller
        sentry_sdk.capture_exception(e)
        return jsonify({"error": "Internal server error", "status": "error"}), 500


if __name__ == "__main__":
    jellyfish.run(host="127.0.0.1", port=5000, debug=True)
