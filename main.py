import asyncio
import json
import os
import subprocess
import sys

import decky

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buttons import BackButtons  # noqa: E402
from color_engine import (  # noqa: E402
    NEUTRAL, PRESETS, build_ahead, clean_values, cube_for, forget_cubes)
import effects  # noqa: E402

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
# The path is passed to a gamescope command that splits on spaces, so the plugin
# folder name must not contain any.
CUBE = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "deckpalette.cube")
SOCKET = "gamescope-0"
SHADERS = os.path.join(decky.DECKY_USER_HOME, ".local/share/gamescope/reshade/Shaders")
WATCH_SECONDS = 3
MAX_CUSTOM = 24
MAX_NAME = 24


def runtime_dir() -> str:
    return f"/run/user/{os.getuid() or 1000}"


def system_env() -> dict:
    # Decky's bundled libraries break system programs, so drop its overrides.
    env = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "LD_PRELOAD")}
    if os.environ.get("LD_LIBRARY_PATH_ORIG"):
        env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
    env["XDG_RUNTIME_DIR"] = runtime_dir()
    env["GAMESCOPE_WAYLAND_DISPLAY"] = SOCKET
    return env


def write_atomic(path: str, text: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def set_look(*args: str) -> bool:
    try:
        res = subprocess.run(["gamescopectl", "set_look", *args], env=system_env(),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3)
    except (OSError, subprocess.SubprocessError) as e:
        decky.logger.warning(f"set_look failed: {e}")
        return False
    text = res.stdout.decode(errors="replace").strip()
    ok = res.returncode == 0 and "error" not in text.lower() and "not found" not in text.lower()
    if not ok:
        decky.logger.warning(f"set_look failed ({res.returncode}): {text}")
    return ok


def show(values: dict) -> bool:
    """Blocking. Neutral removes our table, and leaves Steam's own filters alone
    if we never loaded one. The file's existence records that ours is loaded."""
    if values == NEUTRAL:
        if not os.path.exists(CUBE):
            return True
        if not set_look():
            return False
        os.remove(CUBE)
        return True
    try:
        write_atomic(CUBE, cube_for(values))
    except OSError as e:
        decky.logger.error(f"could not write colour table: {e}")
        return False
    return set_look(CUBE)


def show_effect(target) -> bool:
    """Blocking. target is (effect, strength), or None for no effect."""
    try:
        if target:
            effects.turn_on(SHADERS, system_env(), *target)
        else:
            effects.turn_off(SHADERS, system_env())
        return True
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        decky.logger.warning(f"effect {target} failed: {e}")
        return False


class Plugin:
    def __init__(self):
        self.enabled = True
        self.base = dict(NEUTRAL)
        self.games = {}  # appid -> {"name", "active", "values"}
        self.game = None  # {"appid", "name"} while a game runs
        self.custom = []  # presets you saved: {"name", "values"}
        self.skipped = set()  # presets the back buttons pass over
        self.comparing = False
        # Back-button testing. Deliberately not saved, so it can't be left on
        # by accident after a restart.
        self.buttons = None
        self.buttons_task = None
        self.preview = None  # preset on screen in place of the saved values
        self.press_task = None
        self.presses = 0
        self.pressed_effect = False
        # Deliberately not saved: an effect that crashes gamescope must not come
        # back by itself.
        self.effect = None
        self.strengths = dict(effects.DEFAULTS)
        self.effect_shown = None
        self.effect_ok = True
        self.effect_session = None  # which gamescope the effect was turned on in
        self.effect_note = ""
        self.ok = True
        self.shown = None
        self.lock = None
        self.watcher = None

    # ---- settings ----

    def load(self):
        try:
            with open(SETTINGS) as f:
                data = json.load(f)
            games = {
                str(appid): {
                    "name": str(g.get("name", "")),
                    "active": bool(g.get("active", True)),
                    "values": clean_values(g.get("values")),
                }
                for appid, g in data.get("games", {}).items()
            }
            self.enabled = bool(data.get("enabled", True))
            self.base = clean_values(data.get("base"))
            self.games = games
            self.custom = [{"name": str(p["name"]), "values": clean_values(p.get("values"))}
                           for p in data.get("custom", [])]
            self.skipped = {str(name) for name in data.get("skipped", [])}
        except FileNotFoundError:
            pass
        except Exception as e:
            decky.logger.error(f"settings unreadable, starting fresh: {e}")
            try:
                os.replace(SETTINGS, SETTINGS + ".broken")
            except OSError:
                pass

    def save(self):
        write_atomic(SETTINGS, json.dumps(
            {"enabled": self.enabled, "base": self.base, "games": self.games,
             "custom": self.custom, "skipped": sorted(self.skipped)}, indent=1))

    # ---- what should be on screen ----

    def own_profile(self):
        profile = self.games.get(self.game["appid"]) if self.game else None
        return profile if profile and profile["active"] else None

    def saved_values(self) -> dict:
        profile = self.own_profile()
        return profile["values"] if profile else self.base

    def values(self) -> dict:
        return self.preview["values"] if self.preview else self.saved_values()

    def target(self) -> dict:
        return dict(self.values()) if self.enabled and not self.comparing else dict(NEUTRAL)

    async def apply(self, force: bool = False):
        # The target is read inside the lock, so a queue of slider moves
        # collapses to the newest one.
        async with self.lock:
            loop = asyncio.get_running_loop()
            target = self.target()
            if force or not self.ok or target != self.shown:
                self.ok = await loop.run_in_executor(None, show, target)
                self.shown = target if self.ok else None
            self.check_effect()
            target = self.effect_target()
            if target != self.effect_shown or not self.effect_ok:
                self.effect_ok = await loop.run_in_executor(None, show_effect, target)
                self.effect_shown = target if self.effect_ok else None

    def effect_target(self):
        """Effects run over games only, and "Show original" hides them too."""
        if self.effect and self.game and self.enabled and not self.comparing:
            return (self.effect, self.strengths[self.effect])
        return None

    def check_effect(self) -> bool:
        """Turn the effect off if gamescope restarted under it: it may have crashed."""
        if not self.effect or self.gamescope_id() == self.effect_session:
            return False
        decky.logger.warning(f"gamescope restarted with {self.effect} chosen; effects are off")
        self.effect = self.effect_shown = None
        self.effect_ok = True
        self.effect_note = "The screen restarted while an effect was chosen, so it was turned off."
        return True

    def gamescope_id(self):
        try:
            st = os.stat(os.path.join(runtime_dir(), SOCKET))
            return (st.st_ino, st.st_mtime_ns)
        except OSError:
            return None

    # ---- back-button testing ----

    def presets(self) -> list:
        return PRESETS + self.custom

    def step_preview(self, step: int):
        """Move through your own settings plus every chosen preset that differs."""
        saved = self.saved_values()
        looks = [None] + [
            p for p in self.presets() if p["values"] != saved and p["name"] not in self.skipped]
        at = looks.index(self.preview) if self.preview in looks else 0
        self.preview = looks[(at + step) % len(looks)]
        self.comparing = False

    def step_effect(self, step: int):
        order = [""] + [e["id"] for e in effects.EFFECTS]
        self.choose_effect(order[(order.index(self.effect or "") + step) % len(order)])
        self.comparing = False

    def choose_effect(self, effect: str):
        self.effect = effect or None
        self.effect_session = self.gamescope_id()
        self.effect_note = ""

    def label(self) -> str:
        """What the last back-button press chose."""
        if not self.pressed_effect:
            return self.look_name() if self.ok else "Couldn't apply the colours"
        if not self.effect:
            return "Effects off"
        name = next(e["name"] for e in effects.EFFECTS if e["id"] == self.effect)
        if not self.effect_ok:
            return f"Couldn't show {name}"
        return f"Effect: {name}" + ("" if self.game else " (once a game is open)")

    def look_name(self) -> str:
        if self.comparing:
            return "Original (comparing)"
        if self.preview:
            return self.preview["name"]
        saved = self.saved_values()
        return next((p["name"] for p in self.presets() if p["values"] == saved), "Your settings")

    def on_press(self, button: str):
        if not self.enabled:
            return
        if button in ("L4", "R4"):
            self.step_preview(1 if button == "R4" else -1)
        elif button in ("L5", "R5"):
            self.step_effect(1 if button == "R5" else -1)
        else:
            return
        self.pressed_effect = button in ("L5", "R5")
        self.presses += 1
        # In its own task, so loading colours never delays reading buttons.
        if self.press_task is None or self.press_task.done():
            self.press_task = asyncio.get_running_loop().create_task(self.show_press())

    async def show_press(self):
        handled = None
        while handled != self.presses:  # pressed again while loading
            handled = self.presses
            # Named first: loading is the slower half.
            await decky.emit("look_changed", await self.get_state())
            was_ok = (self.ok, self.effect_ok)
            await self.apply()
            if (self.ok, self.effect_ok) != was_ok:
                await decky.emit("look_changed", await self.get_state())

    def stop_testing(self):
        if self.buttons_task:
            self.buttons_task.cancel()
        self.buttons = self.buttons_task = self.preview = None
        forget_cubes()

    async def watch(self):
        """gamescope forgets the table when it restarts; load it again."""
        applied_for = None
        while True:
            try:
                if self.check_effect():
                    await decky.emit("effect_stopped", await self.get_state())
                current = self.gamescope_id()
                if current and (current != applied_for or not self.ok):
                    if current != applied_for:
                        await asyncio.sleep(2)  # let it finish starting
                    await self.apply(force=True)
                    if self.ok:
                        applied_for = current
            except Exception as e:
                decky.logger.warning(f"watch: {e}")
            await asyncio.sleep(WATCH_SECONDS)

    # ---- called by the panel ----

    async def get_state(self) -> dict:
        return {
            "enabled": self.enabled,
            "comparing": self.comparing,
            "game": self.game,
            "own": self.own_profile() is not None,
            "values": dict(self.values()),
            "ok": self.ok,
            "presets": PRESETS + [{**p, "custom": True} for p in self.custom],
            "skipped": sorted(self.skipped),
            "testing": self.buttons is not None,
            "buttons_found": bool(self.buttons and self.buttons.connected),
            "previewing": self.preview is not None,
            "look": self.look_name(),
            "label": self.label(),
            "effects": effects.EFFECTS,
            "effect": self.effect or "",
            "strength": self.strengths.get(self.effect, 0),
            "effect_ok": self.effect_ok,
            "effect_note": self.effect_note,
        }

    async def set_values(self, appid: str, values: dict) -> dict:
        """appid says which profile the sliders were showing ("" = all games), so
        a late slider event can't land on a game that has just started."""
        values = clean_values(values)
        if appid:
            if appid in self.games:
                self.games[appid]["values"] = values
        else:
            self.base = values
        self.preview = None
        self.save()
        await self.apply()
        return await self.get_state()

    async def set_enabled(self, enabled: bool) -> dict:
        self.enabled = bool(enabled)
        self.comparing = False
        if not self.enabled:
            self.stop_testing()
        self.save()
        await self.apply()
        return await self.get_state()

    async def set_effect(self, effect: str) -> dict:
        """"" turns effects off."""
        if effect and effect not in effects.DEFAULTS:
            raise ValueError("unknown effect")
        self.choose_effect(effect)
        await self.apply()
        return await self.get_state()

    async def set_strength(self, effect: str, strength: int) -> dict:
        if effect in effects.DEFAULTS:
            self.strengths[effect] = effects.clean_strength(strength)
            await self.apply()
        return await self.get_state()

    async def set_comparing(self, on: bool) -> dict:
        self.comparing = bool(on)
        await self.apply()
        return await self.get_state()

    async def set_testing(self, on: bool) -> dict:
        if on and self.buttons is None:
            self.buttons = BackButtons(self.on_press)
            self.buttons_task = asyncio.get_running_loop().create_task(self.buttons.run())
            asyncio.get_running_loop().run_in_executor(None, build_ahead, self.presets())
            await asyncio.sleep(0.1)  # long enough to know whether it connected
        elif not on:
            self.stop_testing()
            self.comparing = False
            await self.apply()
        return await self.get_state()

    async def save_preset(self, name: str, values: dict) -> dict:
        """Saving under the name of one of your own presets replaces it."""
        name = " ".join(str(name).split())[:MAX_NAME].strip()
        if not name:
            raise ValueError("a preset needs a name")
        if any(p["name"].lower() == name.lower() for p in PRESETS):
            raise ValueError("that name belongs to a built-in preset")
        saved = {"name": name, "values": clean_values(values)}
        at = next((i for i, p in enumerate(self.custom) if p["name"].lower() == name.lower()), None)
        if at is not None:
            if self.custom[at]["name"] in self.skipped:
                self.skipped.remove(self.custom[at]["name"])
                self.skipped.add(name)
            self.custom[at] = saved
        elif len(self.custom) < MAX_CUSTOM:
            self.custom.append(saved)
        else:
            raise ValueError("too many presets")
        self.save()
        return await self.get_state()

    async def delete_preset(self, name: str) -> dict:
        """What's on screen stays: only the saved preset goes."""
        self.custom = [p for p in self.custom if p["name"] != name]
        self.skipped.discard(name)
        if self.preview and self.preview not in self.presets():
            self.preview = None
            await self.apply()
        self.save()
        return await self.get_state()

    async def set_skipped(self, name: str, skip: bool) -> dict:
        (self.skipped.add if skip else self.skipped.discard)(name)
        self.save()
        return await self.get_state()

    async def set_game(self, appid: str, name: str) -> dict:
        self.game = {"appid": str(appid), "name": str(name)} if appid else None
        await self.apply()
        return await self.get_state()

    async def set_own(self, appid: str, on: bool) -> dict:
        """Turning a game's profile off keeps its values for next time."""
        if appid in self.games:
            self.games[appid]["active"] = bool(on)
        elif on and self.game and self.game["appid"] == appid:
            self.games[appid] = {"name": self.game["name"], "active": True, "values": dict(self.base)}
        self.save()
        await self.apply()
        return await self.get_state()

    # ---- lifecycle ----

    async def _main(self):
        self.lock = asyncio.Lock()
        self.load()
        # Clears an effect left behind if the plugin was stopped abruptly.
        await asyncio.get_running_loop().run_in_executor(None, show_effect, None)
        self.watcher = asyncio.get_running_loop().create_task(self.watch())
        decky.logger.info("DeckPalette started")

    async def _unload(self):
        if self.watcher:
            self.watcher.cancel()
        self.stop_testing()
        # Called directly: the event loop is shutting down here.
        show_effect(None)
        show(dict(NEUTRAL))

    async def _uninstall(self):
        show_effect(None)
        show(dict(NEUTRAL))
