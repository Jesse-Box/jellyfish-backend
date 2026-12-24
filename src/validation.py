from .parsers import (
    COLOR_FORMATS,
    detect_format,
    is_valid_color,
    normalize_format,
    parse_color,
)


def is_valid_hex(color):
    if not isinstance(color, str):
        return False
    color = color.strip()
    if not color.startswith("#"):
        return False
    hex_part = color[1:]
    if len(hex_part) not in [3, 6]:
        return False
    try:
        int(hex_part, 16)
        return True
    except ValueError:
        return False


def normalize_hex(color):
    color = color.strip()
    if len(color) == 4:  # #RGB -> #RRGGBB
        return "#" + "".join([c * 2 for c in color[1:]])
    return color


def validate_request(request):
    if not request.is_json:
        return "Content-Type must be application/json"

    data = request.get_json(silent=True)

    if data is None:
        return "Request body must be valid JSON"

    if not data:
        return "No JSON data provided"

    if not isinstance(data, dict):
        return "Request body must be a JSON object"

    background_color = data.get("backgroundColor")
    foreground_color = data.get("foregroundColor")
    color_format = data.get("colorFormat")

    if not background_color:
        return "backgroundColor is required"

    if not foreground_color:
        return "foregroundColor is required"

    if not color_format:
        return "colorFormat is required"

    if color_format not in COLOR_FORMATS:
        expected = ", ".join(COLOR_FORMATS)
        return f"Invalid colorFormat: {color_format}. Expected one of: {expected}"

    if not is_valid_color(background_color):
        return f"Invalid backgroundColor format: {background_color}"

    if normalize_format(detect_format(background_color)) != color_format:
        return (
            f"backgroundColor does not match colorFormat "
            f"'{color_format}': {background_color}"
        )

    if parse_color(background_color)[3] < 1:
        return f"backgroundColor must be fully opaque: {background_color}"


def validate_foreground_list(foreground_list, color_format):
    for i, color in enumerate(foreground_list):
        if not is_valid_color(color):
            return f"Invalid foregroundColor format at index {i}: {color}"

        if normalize_format(detect_format(color)) != color_format:
            return (
                f"foregroundColor at index {i} does not match colorFormat "
                f"'{color_format}': {color}"
            )
