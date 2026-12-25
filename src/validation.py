from typing import NamedTuple, NotRequired, TypedDict

from flask import Request

from .parsers import (
    COLOR_FORMATS,
    ColorError,
    ColorFailure,
    detect_format,
    format_article,
    normalize_format,
    parse_color,
)

_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_HEX_LENGTHS = frozenset({3, 4, 6, 8})


class ValidationError(TypedDict):
    field: str
    message: str
    index: NotRequired[int]
    value: NotRequired[object]
    id: NotRequired[str]
    channel: NotRequired[str]
    reason: NotRequired[str]


class Finding(NamedTuple):
    prose: str
    error: ValidationError


def _locate(field: str, index: int | None, message: str) -> str:
    if message.startswith(field):
        return message
    if index is None:
        return f"{field}: {message}"
    return f"{field} at index {index}: {message}"


def _finding(
    field: str,
    message: str,
    prose: str | None = None,
    index: int | None = None,
    identifier: str | None = None,
    reason: str | None = None,
    channel: str | None = None,
) -> Finding:
    error: ValidationError = {"field": field, "message": message}

    if index is not None:
        error["index"] = index

    if identifier is not None:
        error["id"] = identifier

    if channel is not None:
        error["channel"] = channel

    if reason is not None:
        error["reason"] = reason

    return Finding(prose if prose is not None else message, error)


def _finding_with_value(
    field: str,
    message: str,
    value: object,
    prose: str | None = None,
    index: int | None = None,
    identifier: str | None = None,
    reason: str | None = None,
    channel: str | None = None,
) -> Finding:
    finding = _finding(field, message, prose, index, identifier, reason, channel)
    finding.error["value"] = value
    return finding


def _mismatch(value: object, color_format: str) -> ColorFailure:
    return ColorFailure(
        None,
        "format-mismatch",
        f'Expected {format_article(color_format)} {color_format} color, got "{value}".',
    )


def _diagnose_undetectable(value: str, color_format: str) -> ColorFailure:
    if color_format == "named":
        return ColorFailure(
            None, "unrecognised-color", f'"{value}" is not a CSS color name.'
        )

    if color_format == "hex" and value.startswith("#"):
        digits = value[1:]

        if any(digit not in _HEX_DIGITS for digit in digits):
            return ColorFailure(
                None,
                "hex-bad-digits",
                f'Hex colors use digits 0-9 and letters a-f, got "{value}".',
            )

        if len(digits) not in _HEX_LENGTHS:
            return ColorFailure(
                None,
                "hex-bad-length",
                f"Hex colors have 3, 4, 6 or 8 digits, got {len(digits)}.",
            )

    return _mismatch(value, color_format)


def diagnose_color(value: object, color_format: str) -> list[ColorFailure]:
    if not isinstance(value, str):
        return [_mismatch(value, color_format)]

    detected = detect_format(value)

    if detected is None:
        return [_diagnose_undetectable(value, color_format)]

    try:
        parse_color(value)
    except ColorError as error:
        return error.failures

    if normalize_format(detected) != color_format:
        return [_mismatch(value, color_format)]

    return []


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
                "foregroundColor must be either all strings or all objects, not a mix.",
            )
        ]

    seen: set[str] = set()

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor must be an object with a value.",
                    f"foregroundColor at index {index} must be an object with a value.",
                    index,
                )
            ]

        fields: dict[object, object] = dict(item)

        if "value" not in fields:
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor is missing value.",
                    f"foregroundColor at index {index} is missing value.",
                    index,
                )
            ]

        if not isinstance(fields.get("value"), str):
            return [
                _finding(
                    "foregroundColor",
                    "foregroundColor value must be a string.",
                    f"foregroundColor value at index {index} must be a string.",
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
                    "foregroundColor id must be a non-empty string.",
                    f"foregroundColor id at index {index} must be a non-empty string.",
                    index,
                )
            ]

        if identifier in seen:
            return [
                _finding(
                    "foregroundColor",
                    f"Duplicate foregroundColor id: {identifier}.",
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
        return [_finding("body", "Content-Type must be application/json.")]

    data = request.get_json(silent=True)

    if data is None:
        return [_finding("body", "Request body must be valid JSON.")]

    if not data:
        return [_finding("body", "No JSON data provided.")]

    if not isinstance(data, dict):
        return [_finding("body", "Request body must be a JSON object.")]

    fields: dict[object, object] = dict(data)
    background_color = fields.get("backgroundColor")
    foreground_color = fields.get("foregroundColor")
    color_format = fields.get("colorFormat")

    if not background_color:
        return [_finding("backgroundColor", "backgroundColor is required.")]

    if not foreground_color:
        return [_finding("foregroundColor", "foregroundColor is required.")]

    if not color_format:
        return [_finding("colorFormat", "colorFormat is required.")]

    if color_format not in COLOR_FORMATS:
        expected = ", ".join(COLOR_FORMATS)
        return [
            _finding_with_value(
                "colorFormat",
                f"Invalid colorFormat: {color_format}. Expected one of: {expected}.",
                color_format,
            )
        ]

    return validate_foreground_shape(foreground_color)


def validate_background(background_color: object, color_format: str) -> list[Finding]:
    failures = diagnose_color(background_color, color_format)

    if failures:
        return [
            _finding_with_value(
                "backgroundColor",
                failure.message,
                background_color,
                _locate("backgroundColor", None, failure.message),
                None,
                None,
                failure.reason,
                failure.channel,
            )
            for failure in failures
        ]

    if isinstance(background_color, str) and parse_color(background_color)[3] < 1:
        message = f'backgroundColor must be fully opaque, got "{background_color}".'
        return [
            _finding_with_value(
                "backgroundColor",
                message,
                background_color,
                _locate("backgroundColor", None, message),
                None,
                None,
                "not-opaque",
            )
        ]

    return []


def validate_foreground_list(
    foreground_list: list[tuple[object, str | None]], color_format: str
) -> list[Finding]:
    findings: list[Finding] = []

    for index, (color, identifier) in enumerate(foreground_list):
        for failure in diagnose_color(color, color_format):
            findings.append(
                _finding_with_value(
                    "foregroundColor",
                    failure.message,
                    color,
                    _locate("foregroundColor", index, failure.message),
                    index,
                    identifier,
                    failure.reason,
                    failure.channel,
                )
            )

    return findings
