from typing import NamedTuple, NotRequired, TypedDict

from flask import Request

from .parsers import (
    COLOR_FORMATS,
    detect_format,
    is_valid_color,
    normalize_format,
    parse_color,
)


class ValidationError(TypedDict):
    field: str
    message: str
    index: NotRequired[int]
    value: NotRequired[object]
    id: NotRequired[str]


class Finding(NamedTuple):
    prose: str
    error: ValidationError


def _finding(
    field: str,
    message: str,
    prose: str | None = None,
    index: int | None = None,
    identifier: str | None = None,
) -> Finding:
    error: ValidationError = {"field": field, "message": message}

    if index is not None:
        error["index"] = index

    if identifier is not None:
        error["id"] = identifier

    return Finding(prose if prose is not None else message, error)


def _finding_with_value(
    field: str,
    message: str,
    value: object,
    prose: str | None = None,
    index: int | None = None,
    identifier: str | None = None,
) -> Finding:
    finding = _finding(field, message, prose, index, identifier)
    finding.error["value"] = value
    return finding


def foreground_items(foreground_color: object) -> list[tuple[object, str | None]]:
    if not isinstance(foreground_color, list):
        return [(foreground_color, None)]

    items: list[object] = list(foreground_color)
    pairs: list[tuple[object, str | None]] = []

    for item in items:
        if isinstance(item, dict):
            fields: dict[object, object] = dict(item)
            identifier = fields.get("id")
            pairs.append(
                (
                    fields.get("value"),
                    identifier if isinstance(identifier, str) else None,
                )
            )
        else:
            pairs.append((item, None))

    return pairs


def validate_foreground_shape(foreground_color: object) -> list[Finding]:
    if not isinstance(foreground_color, list):
        return []

    items: list[object] = list(foreground_color)
    has_objects = any(isinstance(item, dict) for item in items)

    if not has_objects:
        return []

    if any(isinstance(item, str) for item in items):
        return [
            _finding(
                "foregroundColor",
                "foregroundColor must be either all strings or all objects, not a mix",
            )
        ]

    seen: set[str] = set()

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor must be an object with a value",
                    f"foregroundColor at index {index} must be an object with a value",
                    index,
                )
            ]

        fields: dict[object, object] = dict(item)

        if "value" not in fields:
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor is missing value",
                    f"foregroundColor at index {index} is missing value",
                    index,
                )
            ]

        if not isinstance(fields.get("value"), str):
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor value must be a string",
                    f"foregroundColor value at index {index} must be a string",
                    index,
                )
            ]

        if "id" not in fields:
            continue

        identifier = fields.get("id")

        if not isinstance(identifier, str) or not identifier.strip():
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor id must be a non-empty string",
                    f"foregroundColor id at index {index} must be a non-empty string",
                    index,
                )
            ]

        if identifier in seen:
            return [
                _finding(
                    "foregroundColor",
                    f"Duplicate foregroundColor id: {identifier}",
                    None,
                    index,
                    identifier,
                )
            ]

        seen.add(identifier)

    return []


def validate_request(request: Request) -> list[Finding]:
    """
    Check everything that makes the colours unjudgeable, stopping at the first.

    Returns at most one finding. Without a body, the required fields, a known
    colorFormat and a coherent foregroundColor shape there is no rule to judge
    the colours against, so collecting further failures would be noise. An empty
    list means the request is well formed enough for its colours to be checked,
    which `validate_background` and `validate_foreground_list` then do together.
    """
    if not request.is_json:
        return [_finding("body", "Content-Type must be application/json")]

    data = request.get_json(silent=True)

    if data is None:
        return [_finding("body", "Request body must be valid JSON")]

    if not data:
        return [_finding("body", "No JSON data provided")]

    if not isinstance(data, dict):
        return [_finding("body", "Request body must be a JSON object")]

    fields: dict[object, object] = dict(data)
    background_color = fields.get("backgroundColor")
    foreground_color = fields.get("foregroundColor")
    color_format = fields.get("colorFormat")

    if not background_color:
        return [_finding("backgroundColor", "backgroundColor is required")]

    if not foreground_color:
        return [_finding("foregroundColor", "foregroundColor is required")]

    if not color_format:
        return [_finding("colorFormat", "colorFormat is required")]

    if color_format not in COLOR_FORMATS:
        expected = ", ".join(COLOR_FORMATS)
        return [
            _finding_with_value(
                "colorFormat",
                f"Invalid colorFormat: {color_format}. Expected one of: {expected}",
                color_format,
            )
        ]

    return validate_foreground_shape(foreground_color)


def validate_background(background_color: object, color_format: str) -> list[Finding]:
    if not is_valid_color(background_color):
        return [
            _finding_with_value(
                "backgroundColor",
                f"Invalid backgroundColor format: {background_color}",
                background_color,
            )
        ]

    if normalize_format(detect_format(background_color)) != color_format:
        return [
            _finding_with_value(
                "backgroundColor",
                f"backgroundColor does not match colorFormat "
                f"'{color_format}': {background_color}",
                background_color,
            )
        ]

    if isinstance(background_color, str) and parse_color(background_color)[3] < 1:
        return [
            _finding_with_value(
                "backgroundColor",
                f"backgroundColor must be fully opaque: {background_color}",
                background_color,
            )
        ]

    return []


def validate_foreground_list(
    foreground_list: list[tuple[object, str | None]], color_format: str
) -> list[Finding]:
    findings: list[Finding] = []

    for index, (color, identifier) in enumerate(foreground_list):
        if not is_valid_color(color):
            findings.append(
                _finding_with_value(
                    "foregroundColor",
                    f"Invalid foregroundColor format: {color}",
                    color,
                    f"Invalid foregroundColor format at index {index}: {color}",
                    index,
                    identifier,
                )
            )
            continue

        if normalize_format(detect_format(color)) != color_format:
            findings.append(
                _finding_with_value(
                    "foregroundColor",
                    f"foregroundColor does not match colorFormat "
                    f"'{color_format}': {color}",
                    color,
                    f"foregroundColor at index {index} does not match colorFormat "
                    f"'{color_format}': {color}",
                    index,
                    identifier,
                )
            )

    return findings
