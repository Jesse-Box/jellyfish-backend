import math
import re
from typing import NamedTuple, cast

from .named_colors import NAMED_COLORS

type RGB = tuple[int, int, int]
type RGBA = tuple[int, int, int, float]

# ── Format detection ──────────────────────────────────────────────────────────

_PATTERNS: dict[str, re.Pattern[str]] = {
    "hex": re.compile(r"^#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$"),
    "rgba": re.compile(r"^rgba\(", re.IGNORECASE),
    "rgb": re.compile(r"^rgb\(", re.IGNORECASE),
    "hsl": re.compile(r"^hsl\(", re.IGNORECASE),
    "hwb": re.compile(r"^hwb\(", re.IGNORECASE),
    "oklch": re.compile(r"^oklch\(", re.IGNORECASE),
    "oklab": re.compile(r"^oklab\(", re.IGNORECASE),
    "lch": re.compile(r"^lch\(", re.IGNORECASE),
    "lab": re.compile(r"^lab\(", re.IGNORECASE),
}

COLOR_FORMATS: tuple[str, ...] = (
    "named",
    "hex",
    "rgb",
    "hsl",
    "hwb",
    "lab",
    "lch",
    "oklab",
    "oklch",
)

DETECTABLE_FORMATS: tuple[str, ...] = ("named", *_PATTERNS)

COLOR_FORMAT_LABELS: dict[str, str] = {
    "named": "Named",
    "hex": "Hex",
    "rgb": "RGB",
    "hsl": "HSL",
    "hwb": "HWB",
    "lab": "Lab",
    "lch": "LCH",
    "oklab": "OKLab",
    "oklch": "OKLCH",
}

COLOR_FORMAT_EXAMPLES: dict[str, str] = {
    "named": "red",
    "hex": "#ff0000",
    "rgb": "rgb(255 0 0)",
    "hsl": "hsl(0 100% 50%)",
    "hwb": "hwb(0 0% 0%)",
    "lab": "lab(54.29 80.81 69.89)",
    "lch": "lch(54.29 106.84 40.86)",
    "oklab": "oklab(62.8% 0.2248 0.1258)",
    "oklch": "oklch(62.8% 0.2577 29.23)",
}


def describe_formats() -> list[dict[str, str]]:
    return [
        {
            "name": fmt,
            "label": COLOR_FORMAT_LABELS[fmt],
            "example": COLOR_FORMAT_EXAMPLES[fmt],
        }
        for fmt in COLOR_FORMATS
    ]


def detect_format(color: object) -> str | None:
    if not isinstance(color, str):
        return None
    color = color.strip()
    if color.lower() in NAMED_COLORS:
        return "named"
    for fmt, pattern in _PATTERNS.items():
        if pattern.match(color):
            return fmt
    return None


def normalize_format(fmt: str | None) -> str | None:
    return "rgb" if fmt == "rgba" else fmt


def is_valid_color(color: object) -> bool:
    if detect_format(color) is None:
        return False

    try:
        parse_to_rgb(cast(str, color))
    except (ValueError, OverflowError):
        return False

    return True


# ── Helpers ───────────────────────────────────────────────────────────────────

# What 100% means in each slot of a color function. None means the slot is a
# hue, which can't be written as a percentage.
_FULL_SCALE = {
    "rgb": (255, 255, 255),
    "hsl": (None, 100, 100),
    "hwb": (None, 100, 100),
    "lab": (100, 125, 125),
    "lch": (100, 150, None),
    "oklab": (1, 0.4, 0.4),
    "oklch": (1, 0.4, None),
}


_CHANNELS: dict[str, tuple[tuple[str, str], ...]] = {
    "rgb": (("r", "red"), ("g", "green"), ("b", "blue")),
    "hsl": (("h", "hue"), ("s", "saturation"), ("l", "lightness")),
    "hwb": (("h", "hue"), ("w", "whiteness"), ("b", "blackness")),
    "lab": (("l", "lightness"), ("a", "a axis"), ("b", "b axis")),
    "lch": (("l", "lightness"), ("c", "chroma"), ("h", "hue")),
    "oklab": (("l", "lightness"), ("a", "a axis"), ("b", "b axis")),
    "oklch": (("l", "lightness"), ("c", "chroma"), ("h", "hue")),
}

_CHANNEL_NAMES: dict[tuple[str, str], str] = {
    (fmt, key): name for fmt, slots in _CHANNELS.items() for key, name in slots
}

_ALPHA_NAME = "opacity"

_CHANNEL_MESSAGES: dict[str, str] = {
    "not-a-number": "'{name}' must be a number, but string \"{token}\" was sent.",
    "not-finite": "'{name}' must be a finite number, but \"{token}\" was sent.",
    "percentage-not-allowed": (
        "'{name}' can't be a percentage, but \"{token}\" was sent."
    ),
    "angle-not-allowed": "'{name}' can't be an angle, but \"{token}\" was sent.",
    "none-not-allowed": "'{name}' can't be none in comma syntax.",
}

_FORMAT_ARTICLES: dict[str, str] = {
    "named": "a",
    "hex": "a",
    "lab": "a",
    "rgb": "an",
    "hsl": "an",
    "hwb": "an",
    "lch": "an",
    "oklab": "an",
    "oklch": "an",
}


class ColorFailure(NamedTuple):
    channel: str | None
    reason: str
    message: str


class ColorError(ValueError):
    def __init__(self, failures: list[ColorFailure]) -> None:
        super().__init__(failures[0].message if failures else "")
        self.failures = failures


class _SlotError(ValueError):
    def __init__(self, reason: str, token: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.token = token


def channel_name(fmt: str, channel: str) -> str:
    return _CHANNEL_NAMES[(fmt, channel)]


def channel_message(fmt: str, channel: str | None, reason: str, token: str) -> str:
    name = _ALPHA_NAME if channel is None else _CHANNEL_NAMES[(fmt, channel)]
    return _CHANNEL_MESSAGES[reason].format(name=name, token=token)


def format_article(fmt: str) -> str:
    return _FORMAT_ARTICLES[fmt]


# Degrees per unit. Matched as a whole token rather than by suffix, because
# "grad" ends with "rad" and a suffix test would read 200grad as 200 radians.
_DEGREES_PER_UNIT: dict[str, float] = {
    "turn": 360.0,
    "grad": 0.9,
    "deg": 1.0,
    "rad": 180.0 / math.pi,
}

_ANGLE = re.compile(
    r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(turn|grad|deg|rad)$",
    re.IGNORECASE,
)

# The only functions CSS gives a legacy comma-separated form, which forbids none.
_LEGACY_SYNTAX_FORMATS = frozenset({"rgb", "hsl"})


def _finite(text: str, token: str) -> float:
    try:
        number = float(text)
    except ValueError:
        raise _SlotError("not-a-number", token) from None
    if not math.isfinite(number):
        raise _SlotError("not-finite", token)
    return number


def _parse_number(
    token: str, full_scale: float | None, allow_none: bool = True
) -> float:
    """Read one value, turning a percentage or an angle into the slot's own units."""
    if token.lower() == "none":
        if not allow_none:
            raise _SlotError("none-not-allowed", token)
        return 0.0

    angle = _ANGLE.match(token)
    if angle:
        if full_scale is not None:
            raise _SlotError("angle-not-allowed", token)
        return (
            _finite(angle.group(1), token) * _DEGREES_PER_UNIT[angle.group(2).lower()]
        )

    if token.endswith("%"):
        if full_scale is None:
            raise _SlotError("percentage-not-allowed", token)
        return _finite(token[:-1], token) * full_scale / 100

    return _finite(token, token)


def _parse_function(color, fmt):
    """Read a CSS color function into its three values and its opacity (0-1)."""
    inner = re.sub(r"^[a-z]+\(|\)$", "", color.strip(), flags=re.IGNORECASE)
    tokens = [t for t in re.split(r"[\s,/]+", inner.strip()) if t]
    if len(tokens) not in (3, 4):
        raise ColorError(
            [
                ColorFailure(
                    None,
                    "wrong-value-count",
                    f"{fmt}() needs 3 values and an optional opacity,"
                    f" got {len(tokens)}.",
                )
            ]
        )

    slot = normalize_format(fmt)
    allow_none = not ("," in inner and slot in _LEGACY_SYNTAX_FORMATS)
    scales = _FULL_SCALE[slot]
    keys = _CHANNELS[slot]
    values = []
    failures: list[ColorFailure] = []

    for index, (token, scale) in enumerate(zip(tokens, scales)):
        try:
            values.append(_parse_number(token, scale, allow_none))
        except _SlotError as error:
            key = keys[index][0]
            failures.append(
                ColorFailure(
                    key,
                    error.reason,
                    channel_message(slot, key, error.reason, error.token),
                )
            )

    alpha = 1.0

    if len(tokens) == 4:
        try:
            alpha = _clamp(_parse_number(tokens[3], 1, allow_none), 0, 1)
        except _SlotError as error:
            failures.append(
                ColorFailure(
                    None,
                    error.reason,
                    channel_message(slot, None, error.reason, error.token),
                )
            )

    if failures:
        raise ColorError(failures)

    return values, alpha


def _clamp(value, lo=0, hi=255):
    return max(lo, min(hi, value))


def _linearize(c):
    """sRGB channel [0,1] → linear light."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gamma(c):
    """Linear light → sRGB channel [0,1]."""
    if c <= 0.0:
        return 0.0
    if c <= 0.0031308:
        return 12.92 * c
    return 1.055 * (c ** (1 / 2.4)) - 0.055


def _srgb_to_linear(r, g, b):
    """r, g, b 0-255 → linear light triple."""
    return _linearize(r / 255), _linearize(g / 255), _linearize(b / 255)


def _linear_to_srgb(r, g, b):
    """Linear light triple → (r, g, b) 0-255."""
    return (
        _clamp(round(_gamma(r) * 255)),
        _clamp(round(_gamma(g) * 255)),
        _clamp(round(_gamma(b) * 255)),
    )


def _to_polar(a, b):
    """Rectangular a/b axes → (chroma, hue degrees [0,360))."""
    return math.sqrt(a**2 + b**2), math.degrees(math.atan2(b, a)) % 360


def _from_polar(c, h):
    """(chroma, hue degrees) → rectangular a/b axes."""
    return c * math.cos(math.radians(h)), c * math.sin(math.radians(h))


# ── RGB ↔ HSL ─────────────────────────────────────────────────────────────────


def _hsl_to_rgb(h, s, l):
    """h [0,360), s [0,1], l [0,1] → (r, g, b) 0-255."""
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = l - c / 2
    if h < 60:
        r1, g1, b1 = c, x, 0
    elif h < 120:
        r1, g1, b1 = x, c, 0
    elif h < 180:
        r1, g1, b1 = 0, c, x
    elif h < 240:
        r1, g1, b1 = 0, x, c
    elif h < 300:
        r1, g1, b1 = x, 0, c
    else:
        r1, g1, b1 = c, 0, x
    return (round((r1 + m) * 255), round((g1 + m) * 255), round((b1 + m) * 255))


def _rgb_to_hsl(r, g, b):
    """r, g, b 0-255 → (h [0,360), s [0,1], l [0,1])."""
    r_, g_, b_ = r / 255, g / 255, b / 255
    mx, mn = max(r_, g_, b_), min(r_, g_, b_)
    l = (mx + mn) / 2
    if mx == mn:
        return 0.0, 0.0, l
    d = mx - mn
    s = d / (1 - abs(2 * l - 1))
    if mx == r_:
        h = 60 * (((g_ - b_) / d) % 6)
    elif mx == g_:
        h = 60 * ((b_ - r_) / d + 2)
    else:
        h = 60 * ((r_ - g_) / d + 4)
    return h, s, l


# ── RGB ↔ HWB ─────────────────────────────────────────────────────────────────


def _hwb_to_rgb(h, w, b):
    """h [0,360), w [0,1], b [0,1] → (r, g, b) 0-255."""
    if w + b >= 1:
        grey = round(w / (w + b) * 255)
        return grey, grey, grey
    hue_room = 1 - w - b
    return tuple(
        round(channel / 255 * hue_room * 255 + w * 255)
        for channel in _hsl_to_rgb(h, 1.0, 0.5)
    )


def _rgb_to_hwb(r, g, b):
    """r, g, b 0-255 → (h [0,360), w [0,1], b [0,1])."""
    h, _, _ = _rgb_to_hsl(r, g, b)
    w = min(r, g, b) / 255
    bk = 1 - max(r, g, b) / 255
    return h, w, bk


# ── RGB ↔ XYZ (D65) ───────────────────────────────────────────────────────────


def _rgb_to_xyz(r, g, b):
    r_, g_, b_ = _srgb_to_linear(r, g, b)
    x = 0.4124564 * r_ + 0.3575761 * g_ + 0.1804375 * b_
    y = 0.2126729 * r_ + 0.7151522 * g_ + 0.0721750 * b_
    z = 0.0193339 * r_ + 0.1191920 * g_ + 0.9503041 * b_
    return x, y, z


def _xyz_to_rgb(x, y, z):
    r_ = 3.2404542 * x - 1.5371385 * y - 0.4985314 * z
    g_ = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
    b_ = 0.0556434 * x - 0.2040259 * y + 1.0572252 * z
    return _linear_to_srgb(r_, g_, b_)


# ── RGB ↔ Lab ─────────────────────────────────────────────────────────────────

_D65 = (0.95047, 1.00000, 1.08883)
_EPSILON = 216 / 24389
_KAPPA = 24389 / 27


def _xyz_to_lab(x, y, z):
    def f(t):
        return t ** (1 / 3) if t > _EPSILON else (_KAPPA * t + 16) / 116

    fx, fy, fz = f(x / _D65[0]), f(y / _D65[1]), f(z / _D65[2])
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _lab_to_xyz(L, a, b):
    fy = (L + 16) / 116
    fx = a / 500 + fy
    fz = fy - b / 200
    x = _D65[0] * (fx**3 if fx**3 > _EPSILON else (116 * fx - 16) / _KAPPA)
    y = _D65[1] * (((L + 16) / 116) ** 3 if L > _KAPPA * _EPSILON else L / _KAPPA)
    z = _D65[2] * (fz**3 if fz**3 > _EPSILON else (116 * fz - 16) / _KAPPA)
    return x, y, z


def _rgb_to_lab(r, g, b):
    return _xyz_to_lab(*_rgb_to_xyz(r, g, b))


def _lab_to_rgb(L, a, b):
    return _xyz_to_rgb(*_lab_to_xyz(L, a, b))


# ── RGB ↔ LCh ─────────────────────────────────────────────────────────────────


def _rgb_to_lch(r, g, b):
    L, a, bv = _rgb_to_lab(r, g, b)
    return (L, *_to_polar(a, bv))


def _lch_to_rgb(L, C, H):
    return _lab_to_rgb(L, *_from_polar(C, H))


# ── RGB ↔ OKLab / OKLCh ──────────────────────────────────────────────────────


def _rgb_to_oklab(r, g, b):
    r_, g_, b_ = _srgb_to_linear(r, g, b)
    l = 0.4122214708 * r_ + 0.5363325363 * g_ + 0.0514459929 * b_
    m = 0.2119034982 * r_ + 0.6806995451 * g_ + 0.1073969566 * b_
    s = 0.0883024619 * r_ + 0.2817188376 * g_ + 0.6299787005 * b_
    l_, m_, s_ = l ** (1 / 3), m ** (1 / 3), s ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bv = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, a, bv


def _oklab_to_rgb(L, a, b):
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_**3, m_**3, s_**3
    r_ = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g_ = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b_ = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return _linear_to_srgb(r_, g_, b_)


def _rgb_to_oklch(r, g, b):
    L, a, bv = _rgb_to_oklab(r, g, b)
    return (L, *_to_polar(a, bv))


def _oklch_to_rgb(L, C, H):
    return _oklab_to_rgb(L, *_from_polar(C, H))


# ── Public API ────────────────────────────────────────────────────────────────


def parse_color(color: str) -> RGBA:
    """Parse any supported color string to (r, g, b, a): r, g, b 0-255, a 0-1."""
    color = color.strip()
    fmt = detect_format(color)

    if fmt == "named":
        return (*NAMED_COLORS[color.lower()], 1)

    if fmt == "hex":
        digits = color[1:]
        if len(digits) in (3, 4):  # #rgb / #rgba → double every digit
            digits = "".join(c * 2 for c in digits)
        r, g, b, *alpha = bytes.fromhex(digits)
        return r, g, b, alpha[0] / 255 if alpha else 1

    if fmt is None:
        raise ValueError(f"Unsupported color format: {color}")

    (x, y, z), alpha = _parse_function(color, fmt)

    try:
        if fmt in ("rgb", "rgba"):
            rgb = round(x), round(y), round(z)
        elif fmt == "hsl":
            rgb = _hsl_to_rgb(x % 360, y / 100, z / 100)
        elif fmt == "hwb":
            rgb = _hwb_to_rgb(x % 360, y / 100, z / 100)
        elif fmt == "lab":
            rgb = _lab_to_rgb(x, y, z)
        elif fmt == "lch":
            rgb = _lch_to_rgb(x, y, z)
        elif fmt == "oklab":
            rgb = _oklab_to_rgb(x, y, z)
        else:
            rgb = _oklch_to_rgb(x, y, z)
    except (OverflowError, ValueError):
        raise ColorError(
            [
                ColorFailure(
                    None,
                    "not-representable",
                    f'"{color}" can\'t be represented as a color.',
                )
            ]
        ) from None

    return (*(_clamp(channel) for channel in rgb), alpha)


def parse_to_rgb(color: str) -> RGB:
    """Parse any supported color string to (r, g, b), ignoring its opacity."""
    return parse_color(color)[:3]


def _trimmed(value: float, places: int) -> str:
    """A fixed-point number without the zeros that carry nothing, nor a bare -0."""
    written = f"{value:.{places}f}"
    if "." in written:
        written = written.rstrip("0").rstrip(".")
    return "0" if written == "-0" else written


def _ok_lightness(lightness: float, fmt: str, original: str | None) -> str:
    """OKLab/OKLCh lightness, as a percentage when the input wrote one."""
    wrote_percent = original and re.match(
        rf"{fmt}\(\s*[\d.]+%", original, re.IGNORECASE
    )
    if wrote_percent:
        return f"{_trimmed(lightness * 100, 2)}%"
    return _trimmed(lightness, 4)


def rgb_to_format(
    r: int, g: int, b: int, a: float, fmt: str | None, original: str | None = None
) -> str:
    """
    Convert (r, g, b, a) back to the given format string.
    `original` is the original input string (used to preserve % notation in oklch,
    the digit count in hex, and the keyword in named).
    """
    alpha_str = f" / {a}"

    if fmt == "named":
        if a == 1 and original:
            return original
        return f"rgb({r} {g} {b}{alpha_str})"

    if fmt == "hex":
        original_len = len(original.replace("#", "")) if original else 6
        if a == 1 and original_len not in (4, 8):
            return f"#{r:02x}{g:02x}{b:02x}"
        alpha_hex = round(a * 255)
        return f"#{r:02x}{g:02x}{b:02x}{alpha_hex:02x}"

    if fmt == "rgba":
        return f"rgba({r}, {g}, {b}, {a})"

    if fmt == "rgb":
        return f"rgb({r} {g} {b}{alpha_str})"

    if fmt == "hsl":
        h, s, l = _rgb_to_hsl(r, g, b)
        return (
            f"hsl({_trimmed(h, 1)} {_trimmed(s * 100, 1)}%"
            f" {_trimmed(l * 100, 1)}%{alpha_str})"
        )

    if fmt == "hwb":
        h, w, bk = _rgb_to_hwb(r, g, b)
        return (
            f"hwb({_trimmed(h, 3)} {_trimmed(w * 100, 3)}%"
            f" {_trimmed(bk * 100, 3)}%{alpha_str})"
        )

    if fmt == "lab":
        L, av, bv = _rgb_to_lab(r, g, b)
        return f"lab({_trimmed(L, 3)} {_trimmed(av, 3)} {_trimmed(bv, 3)}{alpha_str})"

    if fmt == "lch":
        L, C, H = _rgb_to_lch(r, g, b)
        return f"lch({_trimmed(L, 3)} {_trimmed(C, 3)} {_trimmed(H, 3)}{alpha_str})"

    if fmt == "oklch":
        L, C, H = _rgb_to_oklch(r, g, b)
        return (
            f"oklch({_ok_lightness(L, fmt, original)}"
            f" {_trimmed(C, 6)} {_trimmed(H, 3)}{alpha_str})"
        )

    if fmt == "oklab":
        L, av, bv = _rgb_to_oklab(r, g, b)
        return (
            f"oklab({_ok_lightness(L, fmt, original)}"
            f" {_trimmed(av, 6)} {_trimmed(bv, 6)}{alpha_str})"
        )

    raise ValueError(f"Unsupported format: {fmt}")
