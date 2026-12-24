from flask import Request

from .parsers import (
    COLOR_FORMATS,
    detect_format,
    is_valid_color,
    normalize_format,
    parse_color,
)


def foreground_values(foreground_color: object) -> list[object]:
    if not isinstance(foreground_color, list):
        return [foreground_color]

    items: list[object] = list(foreground_color)
    values: list[object] = []

    for item in items:
        if isinstance(item, dict):
            fields: dict[object, object] = dict(item)
            values.append(fields.get("value"))
        else:
            values.append(item)

    return values


def validate_foreground_shape(foreground_color: object) -> str | None:
    if not isinstance(foreground_color, list):
        return None

    items: list[object] = list(foreground_color)
    has_objects = any(isinstance(item, dict) for item in items)

    if not has_objects:
        return None

    if any(isinstance(item, str) for item in items):
        return "foregroundColor must be either all strings or all objects, not a mix"

    seen: set[str] = set()

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            return f"foregroundColor at index {index} must be an object with a value"

        fields: dict[object, object] = dict(item)

        if "value" not in fields:
            return f"foregroundColor at index {index} is missing value"

        if not isinstance(fields.get("value"), str):
            return f"foregroundColor value at index {index} must be a string"

        if "id" not in fields:
            continue

        identifier = fields.get("id")

        if not isinstance(identifier, str) or not identifier.strip():
            return f"foregroundColor id at index {index} must be a non-empty string"

        if identifier in seen:
            return f"Duplicate foregroundColor id: {identifier}"

        seen.add(identifier)

    return None


def validate_request(request: Request) -> str | None:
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

    shape_error = validate_foreground_shape(foreground_color)

    if shape_error:
        return shape_error

    if not is_valid_color(background_color):
        return f"Invalid backgroundColor format: {background_color}"

    if normalize_format(detect_format(background_color)) != color_format:
        return (
            f"backgroundColor does not match colorFormat "
            f"'{color_format}': {background_color}"
        )

    if parse_color(background_color)[3] < 1:
        return f"backgroundColor must be fully opaque: {background_color}"

    return None


def validate_foreground_list(
    foreground_list: list[object], color_format: str
) -> str | None:
    for i, color in enumerate(foreground_list):
        if not is_valid_color(color):
            return f"Invalid foregroundColor format at index {i}: {color}"

        if normalize_format(detect_format(color)) != color_format:
            return (
                f"foregroundColor at index {i} does not match colorFormat "
                f"'{color_format}': {color}"
            )

    return None
