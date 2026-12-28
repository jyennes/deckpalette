"""Turns slider values into a 3D colour table (.cube) for gamescope.

Works on gamma-encoded RGB in 0..1. Every step keeps pure black at pure black,
so an OLED panel still switches those pixels off.
"""
import functools
import math

GRID = 25  # gamescope resamples to 17, so finer than this only costs time
LUMA = (0.2126, 0.7152, 0.0722)

# name: (min, max, neutral)
CONTROLS = {
    "saturation": (0, 200, 100),
    "vibrance": (-100, 100, 0),
    "contrast": (-100, 100, 0),
    "brightness": (-100, 100, 0),
    "gamma": (-100, 100, 0),
    "temperature": (-100, 100, 0),
    "skin": (0, 100, 0),
    "shadows": (-100, 100, 0),
    "reds": (-100, 100, 0),
    "greens": (-100, 100, 0),
    "blues": (-100, 100, 0),
    "shadow_tint": (-100, 100, 0),
    "highlight_tint": (-100, 100, 0),
}
NEUTRAL = {name: spec[2] for name, spec in CONTROLS.items()}


def preset(name: str, **values) -> dict:
    return {"name": name, "values": {**NEUTRAL, **values}}


# In the order the back buttons step through them.
PRESETS = [
    preset("Original"),
    # Brightness, gamma and contrast all darken shadows, so contrast stays low
    # here; test_vivid_keeps_shadow_detail guards the total.
    preset("Vivid 1", saturation=115, vibrance=10, contrast=5, brightness=-5, gamma=-5, skin=50),
    preset("Vivid 2", saturation=130, vibrance=25, contrast=10, brightness=-5, gamma=-5, skin=50),
    preset("Vivid 3", saturation=150, vibrance=30, contrast=15, brightness=-10, gamma=-5, skin=60),
    preset("Vivid 4", saturation=165, vibrance=40, contrast=15, brightness=-10, gamma=-10, skin=70),
    preset("Vivid 5", saturation=190, vibrance=60, contrast=20, brightness=-10, gamma=-10, skin=75),
    preset("Teal & Orange", saturation=110, vibrance=10, contrast=15, reds=20,
           shadow_tint=-65, highlight_tint=45),
    preset("Golden Hour", saturation=110, vibrance=15, contrast=10, temperature=10, highlight_tint=70),
    preset("Neon", saturation=115, contrast=20, brightness=-5, gamma=-5, skin=100,
           reds=35, greens=-20, blues=80, shadow_tint=-20),
    preset("Lush", saturation=105, vibrance=10, contrast=10, skin=80, greens=60, blues=50),
    preset("Gritty", saturation=60, contrast=45, brightness=-5, shadows=10),
    preset("Cinema", saturation=105, vibrance=10, contrast=30, gamma=-5, temperature=15),
    preset("Noir", saturation=0, contrast=40),
    preset("Night", saturation=90, brightness=-25, temperature=60),
    preset("Dark Game", saturation=105, vibrance=15, gamma=20, shadows=50),
]


def clean_values(raw) -> dict:
    """Clamp to range; anything missing or unusable becomes neutral."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for name, (low, high, neutral) in CONTROLS.items():
        try:
            out[name] = max(low, min(high, int(raw.get(name, neutral))))
        except (TypeError, ValueError, OverflowError):
            out[name] = neutral
    return out


def warm_cool(amount: float, warm=(0.0, 0.16, 0.42), cool=(0.28, 0.09, 0.0)):
    """Channel multipliers. Only ever lowers channels, so whites are tinted
    rather than clipped."""
    cut = warm if amount >= 0 else cool
    return tuple(1 - abs(amount) * x for x in cut)


def hue_of(r, g, b, high, low) -> float:
    """Degrees: red 0, green 120, blue 240."""
    span = high - low
    if high == r:
        return 60 * (((g - b) / span) % 6)
    if high == g:
        return 60 * ((b - r) / span + 2)
    return 60 * ((r - g) / span + 4)


def ramp(x: float, start: float, end: float) -> float:
    return min(1.0, max(0.0, (x - start) / (end - start)))


def skin_weight(hue: float, sat: float) -> float:
    """1 for skin of any depth, 0 for vivid oranges and other hues."""
    if hue > 180:
        hue -= 360
    return ramp(hue, -8, 10) * ramp(hue, 55, 36) * ramp(sat, 0.92, 0.7)


def soft_limit(want: float, room: float) -> float:
    """Full boost up to 60% of the available room, then ease into the limit."""
    if room <= 1e-9:
        return 0.0
    t = want / room
    if t > 0.6:
        t = 0.6 + 0.4 * (1 - math.exp(-(t - 0.6) / 0.4))
    return t * room


def make_transform(values: dict):
    v = clean_values(values)
    saturation = v["saturation"] / 100
    vibrance = v["vibrance"] / 100
    contrast = v["contrast"] / 100 * 0.8
    gain = 2 ** (v["brightness"] / 100)
    exponent = 2 ** (-v["gamma"] / 100)
    lift = v["shadows"] / 100 * (2.0 if v["shadows"] > 0 else 0.8)
    skin = v["skin"] / 100
    reds, greens, blues = v["reds"] / 100, v["greens"] / 100, v["blues"] / 100
    by_hue = bool(reds or greens or blues)
    shadow_cut = warm_cool(v["shadow_tint"] / 100, (0.0, 0.10, 0.35), (0.50, 0.05, 0.0))
    highlight_cut = warm_cool(v["highlight_tint"] / 100, (0.0, 0.08, 0.32), (0.24, 0.06, 0.0))
    split = bool(v["shadow_tint"] or v["highlight_tint"])
    tint = warm_cool(v["temperature"] / 100)

    def tone(x):
        x = x ** exponent
        # S-curve pinned at 0, 0.5 and 1; monotonic while |contrast| < 1.
        return x - contrast * x * (1 - x) * (1 - 2 * x)

    def chroma_scale(c, high, low, hue, sat):
        k = saturation * (1 + vibrance * (1 - (high - low) / high))
        if by_hue:
            # Each colour fades out where the next begins, so every hue is covered.
            from_red = min(hue, 360 - hue)
            k *= (1 + reds * max(0.0, 1 - from_red / 120)
                  + greens * max(0.0, 1 - abs(hue - 120) / 120)
                  + blues * max(0.0, 1 - abs(hue - 240) / 120))
        if skin:
            # Contrast and gamma saturate too, so aim for the colour skin had
            # to begin with, not just for "no extra boost".
            original = sat / ((high - low) / high)
            if k > original:
                k += (original - k) * skin * skin_weight(hue, sat)
        return k

    def transform(r, g, b):
        peak = max(r, g, b)
        if peak <= 0:
            return (0.0, 0.0, 0.0)

        # Shadows and brightness scale all channels together, which keeps hue.
        # Raising brightness rolls off towards white instead of clipping.
        scale = 1 + lift * (1 - peak) ** 4
        lifted = peak * scale
        scale *= gain / (1 + lifted * (gain - 1)) if gain > 1 else gain
        c = [tone(min(1.0, x * scale)) for x in (r, g, b)]

        high, low, floor = max(c), min(c), min(r, g, b)
        if high - low > 1e-9 and peak > floor:
            hue = hue_of(r, g, b, peak, floor)
            y = sum(w * x for w, x in zip(LUMA, c))
            k = chroma_scale(c, high, low, hue, (peak - floor) / peak)
            if k > 1:
                # Most this colour can be boosted before a channel hits 0 or 1.
                room = min((1 - y) / (high - y), y / (y - low)) - 1
                k = 1 + soft_limit(k - 1, room)
            c = [y + (x - y) * k for x in c]

        if split:
            y = sum(w * x for w, x in zip(LUMA, c))
            if y > 0:
                in_shadow, in_light = max(0.0, 1 - y) ** 2, y * y
                shaded = [x * (1 - (1 - m) * in_shadow) for x, m in zip(c, shadow_cut)]
                # Tinted shadows keep their brightness.
                keep = y / sum(w * x for w, x in zip(LUMA, shaded))
                keep = min(keep, max(1.0, 1 / max(shaded)))
                c = [x * keep * (1 - (1 - m) * in_light) for x, m in zip(shaded, highlight_cut)]

        return tuple(min(1.0, max(0.0, x * t)) for x, t in zip(c, tint))

    return transform


def build_cube(values: dict, grid: int = GRID) -> str:
    transform = make_transform(values)
    axis = [i / (grid - 1) for i in range(grid)]
    lines = ['TITLE "DeckPalette"', f"LUT_3D_SIZE {grid}"]
    for b in axis:
        for g in axis:
            for r in axis:  # red changes fastest
                lines.append("%.5f %.5f %.5f" % transform(r, g, b))
    return "\n".join(lines) + "\n"


@functools.lru_cache(maxsize=48)  # about 370 KB each
def _cached_cube(key: tuple) -> str:
    return build_cube(dict(key))


def cube_for(values: dict) -> str:
    """Building a table is slow on a Deck, so recent ones are kept."""
    return _cached_cube(tuple(sorted(values.items())))


def build_ahead(presets: list):
    for p in presets:
        cube_for(p["values"])


def forget_cubes():
    _cached_cube.cache_clear()
