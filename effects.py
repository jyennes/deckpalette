"""Whole-picture effects, drawn by gamescope's built-in ReShade support.

gamescope reads an effect by file name and only once, so every strength gets a
file of its own. It handles one effect at a time.
"""
import os
import re
import subprocess

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shaders")
PROP = "GAMESCOPE_RESHADE_EFFECT"
PREFIX = "DeckPalette-"

# In menu and back-button order. The first five sit in front of "More effects".
EFFECTS = [
    {"id": "hd-look", "name": "HD Look", "hint": "Clarity, sharpening and smoother edges", "default": 50},
    {"id": "sharpen", "name": "Sharpen", "hint": "Crisper fine detail", "default": 50},
    {"id": "clarity", "name": "Clarity", "hint": "Brings out texture", "default": 50},
    {"id": "crt", "name": "CRT", "hint": "Scanlines and a colour mask", "default": 100},
    {"id": "curved-crt", "name": "Curved CRT", "hint": "Old TV with bulging glass", "default": 100},
    {"id": "grain", "name": "Film Grain", "hint": "Subtle moving grain", "default": 50},
    {"id": "sharp-grain", "name": "Sharp + Grain", "hint": "Both together", "default": 50},
    {"id": "bloom", "name": "Bloom", "hint": "Glow around bright areas", "default": 50},
    {"id": "lcd-grid", "name": "LCD Grid", "hint": "Chunky pixels, like an old handheld", "default": 100},
]
DEFAULTS = {e["id"]: e["default"] for e in EFFECTS}


def clean_strength(value) -> int:
    return max(10, min(100, round(float(value) / 10) * 10))


def source(effect: str, strength: int) -> str:
    """The effect as one file, with shared parts and the strength filled in."""
    with open(os.path.join(HERE, effect + ".fx")) as f:
        text = f.read()

    def include(match):
        with open(os.path.join(HERE, match[1])) as part:
            return part.read()
    text = re.sub(r'#include "([\w.]+)"\n', include, text)
    text, found = re.subn(r"(uniform float Strength = )[\d.]+;", rf"\g<1>{strength / 100:.2f};", text)
    if found != 1:
        raise ValueError(f"{effect} has no strength setting, which would crash gamescope")
    return text


def _xprop(env: dict, *args: str) -> str:
    res = subprocess.run(["xprop", "-display", ":0", "-root", *args], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3)
    text = res.stdout.decode(errors="replace").strip()
    if res.returncode:
        raise OSError(text)
    return text


def _set(env: dict, name: str):
    _xprop(env, "-f", PROP, "8u", "-set", PROP, name)


def turn_on(folder: str, env: dict, effect: str, strength: int):
    """Blocking."""
    name = f"{PREFIX}{effect}-{strength}.fx"
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, name + ".tmp")
    with open(tmp, "w") as f:
        f.write(source(effect, strength))
    os.replace(tmp, os.path.join(folder, name))
    _set(env, name)
    _tidy(folder, name)


def turn_off(folder: str, env: dict):
    """Blocking. Leaves an effect that another plugin put there alone."""
    if f'"{PREFIX}' in _xprop(env, PROP):
        _set(env, "")
    _tidy(folder)


def _tidy(folder: str, keep: str = ""):
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if name.startswith(PREFIX) and name != keep:
            os.remove(os.path.join(folder, name))
