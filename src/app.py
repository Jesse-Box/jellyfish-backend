import sentry_sdk
from flask import Flask, Response, jsonify, request
from flask_cors import CORS

from .colors import calculate_transparent_colors, foreground_entries
from .parsers import describe_formats
from .validation import foreground_values, validate_foreground_list, validate_request

sentry_sdk.init(
    dsn="https://5a289d9c36119a97d6c4b2a0c687aa5d@o925438.ingest.us.sentry.io/4509869299073024",
    send_default_pii=False,
    traces_sample_rate=1.0,
    profiles_sample_rate=1.0,
)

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
                "rgba": "#ff0000",
                "rgbaValues": {"r": 255, "g": 0, "b": 0, "a": 1},
                "id": "a1"
            }
        ],
        "status": "success"
    }
    """
    try:
        # Validate request content type
        error = validate_request(request)
        if error:
            return jsonify({"error": error, "status": "error"}), 400

        # Validate foreground color(s)
        foreground_color = request.get_json().get("foregroundColor")
        color_format = request.get_json().get("colorFormat")
        error = validate_foreground_list(
            foreground_values(foreground_color), color_format
        )
        if error:
            return jsonify({"error": error, "status": "error"}), 400

        background_color = request.get_json().get("backgroundColor")

        # Calculate transparent colors
        with sentry_sdk.start_transaction(name="calculate_transparent_colors"):
            results = calculate_transparent_colors(
                foreground_entries(foreground_color), background_color
            )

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
