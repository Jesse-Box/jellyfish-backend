from typing import NamedTuple, NotRequired, TypedDict, cast

from .parsers import (
    RGB,
    RGBA,
    detect_format,
    normalize_format,
    parse_color,
    parse_to_rgb,
    rgb_to_format,
)


class RGBAValues(TypedDict):
    r: int
    g: int
    b: int
    a: float


class ColorResult(TypedDict):
    original: str
    translucent: str
    rgbaValues: RGBAValues
    id: NotRequired[str]


_DEFAULT_ALPHA_STEPS = 100
_EIGHT_BIT_ALPHA_STEPS = 255
_ALPHA_DECIMALS = 6

_ALPHA_STEPS_BY_FORMAT: dict[str | None, int] = {"hex": _EIGHT_BIT_ALPHA_STEPS}


class ForegroundEntry(NamedTuple):
    value: str
    id: str | None = None


def foreground_entries(foreground_color: object) -> list[ForegroundEntry]:
    if isinstance(foreground_color, str):
        return [ForegroundEntry(foreground_color)]

    if not isinstance(foreground_color, list):
        return []

    items: list[object] = list(foreground_color)
    entries: list[ForegroundEntry] = []

    for item in items:
        if isinstance(item, dict):
            fields: dict[object, object] = dict(item)
            value = fields.get("value")
            identifier = fields.get("id")
            if isinstance(value, str):
                entries.append(
                    ForegroundEntry(
                        value, identifier if isinstance(identifier, str) else None
                    )
                )
        elif isinstance(item, str):
            entries.append(ForegroundEntry(item))

    return entries


def _clamp_channel(value: int) -> int:
    return max(0, min(255, value))


def blend_channel(bg: float, fg: float, alpha: float) -> int:
    return round(alpha * fg + (1 - alpha) * bg)


def _reported(match: list[float] | None) -> list[float] | None:
    if match is None:
        return None

    r, g, b, alpha = match
    return [r, g, b, 1 if alpha == 1.0 else round(alpha, _ALPHA_DECIMALS)]


def find_best_rgba_match(
    target_rgb: RGB, background_rgb: RGB, alpha_steps: int = _DEFAULT_ALPHA_STEPS
) -> list[float] | None:
    best_match = None
    min_error = float("inf")

    for step in range(1, alpha_steps + 1):
        alpha = step / alpha_steps

        # The exact foreground this alpha would need, by solving
        # target = alpha * fg + (1 - alpha) * bg for fg
        optimal_fg = [
            (target_rgb[channel] - (1 - alpha) * background_rgb[channel]) / alpha
            for channel in range(3)
        ]
        center = [_clamp_channel(round(value)) for value in optimal_fg]

        for r_offset in [-1, 0, 1]:
            for g_offset in [-1, 0, 1]:
                for b_offset in [-1, 0, 1]:
                    r = _clamp_channel(center[0] + r_offset)
                    g = _clamp_channel(center[1] + g_offset)
                    b = _clamp_channel(center[2] + b_offset)

                    blended = [
                        blend_channel(background_rgb[0], r, alpha),
                        blend_channel(background_rgb[1], g, alpha),
                        blend_channel(background_rgb[2], b, alpha),
                    ]
                    error = sum(
                        pow(blended[channel] - target_rgb[channel], 2)
                        for channel in range(3)
                    )

                    breaks_tie_with_more_alpha = (
                        best_match is not None
                        and error == min_error
                        and alpha > best_match[3]
                    )

                    if error < min_error or breaks_tie_with_more_alpha:
                        min_error = error
                        best_match = [r, g, b, alpha]

                    if error == 0:
                        return _reported(best_match)
    return _reported(best_match)


def composite_errors(
    foreground_colors: list[ForegroundEntry],
    results: list[ColorResult],
    background_color: str,
) -> list[int]:
    """How far each solved colour lands from the colour that was asked for.

    One channel distance per result, zero when the returned string composites
    back to the requested colour exactly. A foreground that already carries
    opacity is echoed rather than solved, so it has no solution to be accurate
    about and contributes nothing.
    """
    background_rgb = parse_to_rgb(background_color)
    errors = []

    for entry, result in zip(foreground_colors, results):
        target_r, target_g, target_b, alpha = parse_color(entry.value)
        if alpha < 1:
            continue

        r, g, b, returned_alpha = parse_color(result["translucent"])
        errors.append(
            max(
                abs(blend_channel(background_rgb[0], r, returned_alpha) - target_r),
                abs(blend_channel(background_rgb[1], g, returned_alpha) - target_g),
                abs(blend_channel(background_rgb[2], b, returned_alpha) - target_b),
            )
        )

    return errors


def calculate_transparent_colors(
    foreground_colors: list[ForegroundEntry],
    background_color: str,
) -> list[ColorResult]:
    """
    Calculate transparent RGBA values for given foreground colors against a background.

    Args:
        foreground_colors: entries each pairing a color with an optional
            client-supplied id
        background_color: str - background color (any supported format)

    Returns:
        list of dict - each containing the original color string, the calculated result,
        and the entry's id when one was supplied
    """
    background_rgb = parse_to_rgb(background_color)
    results: list[ColorResult] = []

    for entry in foreground_colors:
        color = entry.value
        target_r, target_g, target_b, alpha = parse_color(color)

        if alpha < 1:  # Already see-through: nothing to calculate, hand it back
            r, g, b = target_r, target_g, target_b
            result: ColorResult = {
                "original": color,
                "translucent": color,
                "rgbaValues": {"r": r, "g": g, "b": b, "a": round(alpha, 3)},
            }
        else:
            fmt = normalize_format(detect_format(color))
            match = find_best_rgba_match(
                (target_r, target_g, target_b),
                background_rgb,
                _ALPHA_STEPS_BY_FORMAT.get(fmt, _DEFAULT_ALPHA_STEPS),
            )
            r, g, b, a = cast(RGBA, match)
            result = {
                "original": color,
                "translucent": rgb_to_format(r, g, b, a, fmt, original=color),
                "rgbaValues": {"r": r, "g": g, "b": b, "a": a},
            }

        if entry.id is not None:
            result["id"] = entry.id

        results.append(result)

    return results
