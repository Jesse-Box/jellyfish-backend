from typing import TypedDict, cast

from .parsers import RGB, RGBA, detect_format, parse_color, parse_to_rgb, rgb_to_format


class RGBAValues(TypedDict):
    r: int
    g: int
    b: int
    a: float


class ColorResult(TypedDict):
    original: str
    rgba: str
    rgbaValues: RGBAValues


def blend_channel(bg: float, fg: float, alpha: float) -> int:
    return round(alpha * fg + (1 - alpha) * bg)


def find_best_rgba_match(
    target_rgb: RGB, background_rgb: RGB, alpha_steps: int = 100
) -> list[float] | None:
    best_match = None
    min_error = float("inf")

    for i in range(1, alpha_steps + 1):
        alpha = i / alpha_steps

        # Calculate optimal foreground RGB mathematically for this alpha
        optimal_fg = []
        for j in range(3):
            # Solve: target = alpha * fg + (1 - alpha) * bg
            # Therefore: fg = (target - (1 - alpha) * bg) / alpha
            fg_exact = (target_rgb[j] - (1 - alpha) * background_rgb[j]) / alpha
            optimal_fg.append(fg_exact)

        # Find the nearest integer RGB values to test
        # We'll test a small 3x3x3 grid around the optimal point
        center_r = max(0, min(255, round(optimal_fg[0])))
        center_g = max(0, min(255, round(optimal_fg[1])))
        center_b = max(0, min(255, round(optimal_fg[2])))

        # Test candidates in a 3x3x3 grid around the center
        for r_offset in [-1, 0, 1]:
            for g_offset in [-1, 0, 1]:
                for b_offset in [-1, 0, 1]:
                    r = max(0, min(255, center_r + r_offset))
                    g = max(0, min(255, center_g + g_offset))
                    b = max(0, min(255, center_b + b_offset))

                    blended = [
                        blend_channel(background_rgb[0], r, alpha),
                        blend_channel(background_rgb[1], g, alpha),
                        blend_channel(background_rgb[2], b, alpha),
                    ]

                    error = 0
                    for idx, val in enumerate(blended):
                        error += pow(val - target_rgb[idx], 2)

                    if error < min_error or (
                        error == min_error and alpha > best_match[3]
                        if best_match
                        else False
                    ):
                        min_error = error
                        # Match JavaScript's parseFloat(alpha.toFixed(2))
                        alpha_formatted = float(f"{alpha:.2f}")
                        # Format 1.0 as 1 to match JavaScript
                        if alpha_formatted == 1.0:
                            alpha_formatted = 1
                        best_match = [r, g, b, alpha_formatted]

                    if error == 0:
                        return best_match
    return best_match


def calculate_transparent_colors(
    foreground_colors: str | list[str], background_color: str
) -> list[ColorResult]:
    """
    Calculate transparent RGBA values for given foreground colors against a background.

    Args:
        foreground_colors: str or list of str - color(s) to convert (any supported format)
        background_color: str - background color (any supported format)

    Returns:
        list of dict - each containing original color string and calculated result
    """
    if isinstance(foreground_colors, str):
        foreground_colors = [foreground_colors]

    background_rgb = parse_to_rgb(background_color)
    results: list[ColorResult] = []

    for color in foreground_colors:
        target_r, target_g, target_b, alpha = parse_color(color)

        if alpha < 1:  # Already see-through: nothing to calculate, hand it back
            r, g, b = target_r, target_g, target_b
            results.append(
                {
                    "original": color,
                    "rgba": color,
                    "rgbaValues": {"r": r, "g": g, "b": b, "a": round(alpha, 3)},
                }
            )
            continue

        match = find_best_rgba_match((target_r, target_g, target_b), background_rgb)
        r, g, b, a = cast(RGBA, match)
        fmt = detect_format(color)

        results.append(
            {
                "original": color,
                "rgba": rgb_to_format(r, g, b, a, fmt, original=color),
                "rgbaValues": {"r": r, "g": g, "b": b, "a": a},
            }
        )

    return results
