"""Runs the real backend against a stand-in gamescopectl that logs its arguments."""
import asyncio
import importlib
import logging
import os
import stat
import sys
import tempfile
import types
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
VIVID = {"saturation": 130}


class Backend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "calls")
        self.fail = os.path.join(self.tmp, "fail")
        ctl = os.path.join(self.tmp, "gamescopectl")
        with open(ctl, "w") as f:
            f.write(f'#!/bin/sh\n[ -e "{self.fail}" ] && exit 1\necho "$@" >> "{self.log}"\n')
        os.chmod(ctl, stat.S_IRWXU)
        # Stands in for xprop: remembers the effect gamescope was told to show.
        self.atom = os.path.join(self.tmp, "atom")
        xprop = os.path.join(self.tmp, "xprop")
        with open(xprop, "w") as f:
            f.write(f'''#!/bin/sh
[ -e "{self.fail}" ] && exit 1
if [ "$4" = -f ]; then printf %s "$9" > "{self.atom}"
else printf 'GAMESCOPE_RESHADE_EFFECT(UTF8_STRING) = "%s"\\n' "$(cat "{self.atom}" 2>/dev/null)"; fi
''')
        os.chmod(xprop, stat.S_IRWXU)
        old = os.environ["PATH"]
        os.environ["PATH"] = self.tmp + ":" + old
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        fake = types.ModuleType("decky")
        fake.DECKY_PLUGIN_SETTINGS_DIR = os.path.join(self.tmp, "settings")
        fake.DECKY_PLUGIN_RUNTIME_DIR = os.path.join(self.tmp, "data")
        fake.DECKY_USER_HOME = os.path.join(self.tmp, "home")
        fake.logger = logging.getLogger("test")
        fake.logger.disabled = True
        self.events = []

        async def emit(name, state):
            self.events.append((name, state["look"]))
        fake.emit = emit
        sys.modules["decky"] = fake
        for name in ("main", "buttons", "effects"):
            sys.modules.pop(name, None)
        self.main = importlib.import_module("main")
        self.main.WATCH_SECONDS = 0.05

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def plugin(self):
        p = self.main.Plugin()
        p.lock = asyncio.Lock()
        p.load()
        return p

    def showing(self):
        if not os.path.exists(self.atom):
            return None
        with open(self.atom) as f:
            return f.read()

    def files(self):
        return sorted(os.listdir(self.main.SHADERS)) if os.path.isdir(self.main.SHADERS) else []

    def test_effect_shows_only_over_a_game(self):
        async def go():
            p = self.plugin()
            await p.set_effect("hd-look")
            self.assertIsNone(self.showing())
            await p.set_game("10", "Hades")
            self.assertEqual(self.showing(), "DeckPalette-hd-look-50.fx")
            await p.set_strength("hd-look", 83)
            self.assertEqual(self.showing(), "DeckPalette-hd-look-80.fx")
            self.assertEqual(self.files(), ["DeckPalette-hd-look-80.fx"])
            for hide, back in ((p.set_comparing(True), p.set_comparing(False)),
                               (p.set_enabled(False), p.set_enabled(True)),
                               (p.set_game("", ""), p.set_game("10", "Hades"))):
                await hide
                self.assertEqual((self.showing(), self.files()), ("", []))
                await back
                self.assertEqual(self.showing(), "DeckPalette-hd-look-80.fx")
            s = await p.set_effect("")
            self.assertEqual((s["effect"], self.showing(), self.files()), ("", "", []))
            with self.assertRaises(ValueError):
                await p.set_effect("../evil")
        asyncio.run(go())

    def test_effect_stays_off_after_a_screen_restart(self):
        async def go():
            p, session = self.plugin(), [1]
            p.gamescope_id = lambda: session[0]
            await p.set_game("10", "Hades")
            await p.set_effect("crt")
            self.assertEqual(self.showing(), "DeckPalette-crt-100.fx")
            os.remove(self.atom)  # a new gamescope starts blank
            session[0] = 2
            # The game closing and opening again must not bring it back either.
            await p.set_game("", "")
            s = await p.set_game("10", "Hades")
            self.assertEqual((s["effect"], self.showing()), ("", None))
            self.assertIn("turned off", s["effect_note"])
            s = await p.set_effect("crt")  # choosing it again still works
            self.assertEqual((s["effect_note"], self.showing()), ("", "DeckPalette-crt-100.fx"))
            # The watcher notices by itself and tells the panel.
            session[0] = 3
            self.main.WATCH_SECONDS = 9
            task = asyncio.get_running_loop().create_task(p.watch())
            await asyncio.sleep(0.2)
            task.cancel()
            self.assertEqual((p.effect, self.events[-1][0]), (None, "effect_stopped"))
        asyncio.run(go())

    def test_effect_is_not_remembered_and_leftovers_go(self):
        async def go():
            p = self.plugin()
            await p.set_game("10", "Hades")
            await p.set_effect("grain")
            q = self.plugin()
            self.assertIsNone(q.effect)
            await q._main()
            self.assertEqual((self.showing(), self.files()), ("", []))
            q.watcher.cancel()
        asyncio.run(go())

    def test_effect_from_another_plugin_is_left_alone(self):
        async def go():
            with open(self.atom, "w") as f:
                f.write("Other.fx")
            p = self.plugin()
            await p._main()
            await p.set_game("10", "Hades")
            await p._unload()
        asyncio.run(go())
        self.assertEqual(self.showing(), "Other.fx")

    def test_effect_error_is_reported(self):
        async def go():
            p = self.plugin()
            await p.set_game("10", "Hades")
            open(self.fail, "w").close()
            self.assertFalse((await p.set_effect("bloom"))["effect_ok"])
            os.remove(self.fail)
            self.assertTrue((await p.set_effect("bloom"))["effect_ok"])
        asyncio.run(go())

    def test_every_effect_is_complete_and_has_a_uniform(self):
        effects = self.main.effects
        self.assertEqual(sorted(e["id"] + ".fx" for e in effects.EFFECTS),
                         sorted(f for f in os.listdir(effects.HERE) if f.endswith(".fx")))
        for e in effects.EFFECTS:
            text = effects.source(e["id"], 70)
            self.assertIn("uniform float Strength = 0.70;", text)
            self.assertNotIn("#include", text)
            self.assertEqual(text.count("Strength") > 1, True, e["id"])
        self.assertEqual([effects.clean_strength(v) for v in (0, 44, 46, 999)], [10, 40, 50, 100])

    def test_untouched_plugin_leaves_gamescope_alone(self):
        async def go():
            await self.plugin().apply(force=True)
        asyncio.run(go())
        self.assertEqual(self.calls(), [])

    def test_profiles_switch_with_the_game(self):
        async def go():
            p = self.plugin()
            await p.set_values("", VIVID)
            await p.set_game("10", "Hades")
            s = await p.set_own("10", True)
            self.assertEqual((s["own"], s["values"]["saturation"]), (True, 130))
            await p.set_values("10", {"saturation": 60})
            self.assertEqual((await p.set_game("", ""))["values"]["saturation"], 130)
            self.assertEqual((await p.set_game("10", "Hades"))["values"]["saturation"], 60)
            # A late slider event for "all games" must not touch the game's profile.
            self.assertEqual((await p.set_values("", {"saturation": 140}))["values"]["saturation"], 60)
            self.assertEqual((await p.set_own("10", False))["values"]["saturation"], 140)
            self.assertEqual((await p.set_own("10", True))["values"]["saturation"], 60)
            q = self.plugin()  # after a restart
            self.assertEqual((await q.set_game("10", "Hades"))["values"]["saturation"], 60)
        asyncio.run(go())

    def test_compare_and_disable_clear_then_restore(self):
        async def go():
            p = self.plugin()
            await p.set_values("", VIVID)
            await p.set_comparing(True)
            await p.set_comparing(False)
            await p.set_enabled(False)
            await p.set_enabled(True)
        asyncio.run(go())
        load = "set_look " + self.main.CUBE
        self.assertEqual(self.calls(), [load, "set_look", load, "set_look", load])

    def test_rapid_slider_moves_end_on_the_last(self):
        async def go():
            p = self.plugin()
            await asyncio.gather(*[p.set_values("", {"saturation": s}) for s in range(105, 200, 5)])
            self.assertEqual(p.shown["saturation"], 195)
        asyncio.run(go())
        self.assertLess(len(self.calls()), 5)
        with open(self.main.CUBE) as f:
            self.assertEqual(f.read(), sys.modules["color_engine"].build_cube({"saturation": 195}))

    def test_failure_is_reported_and_retried(self):
        self.main.SOCKET = "sock"
        self.main.runtime_dir = lambda: self.tmp
        open(os.path.join(self.tmp, "sock"), "w").close()

        async def go():
            p = self.main.Plugin()
            await p._main()
            open(self.fail, "w").close()
            self.assertFalse((await p.set_values("", VIVID))["ok"])
            os.remove(self.fail)
            await asyncio.sleep(3)
            self.assertTrue(p.ok)
            count = len(self.calls())
            await asyncio.sleep(0.3)
            self.assertEqual(len(self.calls()), count, "keeps reloading when nothing changed")
            os.utime(os.path.join(self.tmp, "sock"), (1, 1))  # gamescope restarted
            await asyncio.sleep(3)
            self.assertEqual(len(self.calls()), count + 1)
            await p._unload()
            self.assertEqual(self.calls()[-1], "set_look")
        asyncio.run(go())

    def test_missing_gamescopectl(self):
        os.remove(os.path.join(self.tmp, "gamescopectl"))

        async def go():
            self.assertFalse((await self.plugin().set_values("", VIVID))["ok"])
        asyncio.run(go())

    def test_broken_settings_are_kept_aside(self):
        os.makedirs(os.path.dirname(self.main.SETTINGS))
        with open(self.main.SETTINGS, "w") as f:
            f.write("{oops")

        async def go():
            self.assertEqual(self.plugin().base, self.main.NEUTRAL)
        asyncio.run(go())
        self.assertTrue(os.path.exists(self.main.SETTINGS + ".broken"))

    # ---- back buttons ----

    def fake_deck(self):
        """The Deck's three HID interfaces; the gamepad one is a pipe we can write to."""
        b = sys.modules["buttons"]
        b.SYS_HIDRAW, b.DEV = os.path.join(self.tmp, "sys"), os.path.join(self.tmp, "dev")
        b.RETRY_SECONDS = 0.05
        os.makedirs(b.SYS_HIDRAW)
        os.makedirs(b.DEV)
        for n in range(3):
            real = os.path.join(self.tmp, "usb", f"3-3:1.{n}", "hid", "hidraw", f"hidraw{n}")
            os.makedirs(os.path.join(real, "device"))
            with open(os.path.join(real, "device", "uevent"), "w") as f:
                f.write("HID_ID=0003:000028DE:00001205\n")
            os.symlink(real, os.path.join(b.SYS_HIDRAW, f"hidraw{n}"))
        self.pipe = os.path.join(b.DEV, "hidraw2")
        os.mkfifo(self.pipe)
        fd = os.open(self.pipe, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, fd)
        return fd

    @staticmethod
    def report(*bits, kind=9):
        r = bytearray(64)
        r[0], r[2] = 1, kind
        for byte, bit in bits:
            r[byte] |= 1 << bit
        return bytes(r)

    def test_back_buttons_preview_presets(self):
        deck = self.fake_deck()
        L4, R4, A = (13, 1), (13, 2), (8, 7)

        async def press(*bits):
            os.write(deck, self.report(*bits) * 5 + self.report())
            await asyncio.sleep(0.6)

        async def go():
            p = self.plugin()
            await p.set_values("", {"saturation": 120})
            os.write(deck, self.report(R4))  # already held when testing starts
            s = await p.set_testing(True)
            self.assertTrue(s["testing"] and s["buttons_found"])
            await asyncio.sleep(0.2)
            self.assertEqual(p.look_name(), "Your settings")
            os.write(deck, self.report())
            await press(R4)  # holding it counts once
            self.assertEqual(p.look_name(), "Original")
            await press(R4)
            self.assertEqual((p.look_name(), p.shown["saturation"]), ("Vivid 1", 115))
            await press(A)
            os.write(deck, self.report(R4, kind=4))  # not a button report
            await press()
            self.assertEqual(p.look_name(), "Vivid 1")
            for _ in range(3):
                await press(L4)
            self.assertEqual(p.look_name(), "Dark Game")  # wrapped past your own
            self.assertEqual(p.base["saturation"], 120)  # nothing overwritten
            s = await p.set_testing(False)
            self.assertEqual((p.shown["saturation"], s["testing"], s["previewing"]), (120, False, False))
            shown = len(self.events)
            await press(R4)
            self.assertEqual(len(self.events), shown)
        asyncio.run(go())
        self.assertEqual(self.events[:2], [("look_changed", "Original"), ("look_changed", "Vivid 1")])

    def test_l5_and_r5_step_effects(self):
        async def go():
            p = self.plugin()
            labels = []

            async def emit(name, state):
                labels.append(state["label"])
            self.main.decky.emit = emit

            async def press(*names):
                for name in names:
                    p.on_press(name)
                await p.press_task
                return labels[-1]
            self.assertEqual(await press("R5"), "Effect: HD Look (once a game is open)")
            self.assertIsNone(self.showing())
            await p.set_game("10", "Hades")
            self.assertEqual(await press("R5"), "Effect: Sharpen")
            self.assertEqual(self.showing(), "DeckPalette-sharpen-50.fx")
            self.assertEqual(await press("R4"), "Vivid 1")  # looks keep the effect
            self.assertEqual((p.effect, p.shown["saturation"]), ("sharpen", 115))
            self.assertEqual(await press("L5", "L5"), "Effects off")
            self.assertEqual((self.showing(), p.shown["saturation"]), ("", 115))
            self.assertEqual(await press("L5"), "Effect: LCD Grid")  # wraps round
            # Pressed again while loading: ends on the last one, with both applied.
            p.on_press("R5")
            await asyncio.sleep(0)
            self.assertEqual(await press("R5", "R4", "R5", "L5"), "Effect: HD Look")
            self.assertEqual((self.showing(), p.shown["saturation"]), ("DeckPalette-hd-look-50.fx", 130))
            open(self.fail, "w").close()
            self.assertEqual(await press("R5"), "Couldn't show Sharpen")
        asyncio.run(go())

    def test_skipped_presets_are_passed_over_and_remembered(self):
        async def go():
            p = self.plugin()
            for name in ("Vivid 1", "Vivid 2"):
                await p.set_skipped(name, True)
            p = self.plugin()  # after a restart
            p.step_preview(1)
            self.assertEqual(p.look_name(), "Vivid 3")
            p.preview = None
            await p.set_skipped("Vivid 1", False)
            p.step_preview(1)
            self.assertEqual(p.look_name(), "Vivid 1")
            for preset in self.main.PRESETS:
                await p.set_skipped(preset["name"], True)
            p.step_preview(1)
            self.assertIsNone(p.preview)
        asyncio.run(go())

    def test_custom_presets(self):
        async def go():
            p = self.plugin()
            await p.set_values("", {"saturation": 145, "blues": 25})
            self.assertEqual(p.look_name(), "Your settings")
            s = await p.save_preset("  My   Look ", p.values())
            self.assertEqual((s["look"], s["presets"][-1]["custom"]), ("My Look", True))
            p = self.plugin()  # after a restart
            self.assertEqual(p.look_name(), "My Look")
            await p.set_values("", {"saturation": 100})
            p.step_preview(-1)  # the back buttons reach it, after the built-in ones
            self.assertEqual((p.look_name(), p.values()["blues"]), ("My Look", 25))
            await p.save_preset("my look", {"saturation": 160})  # same name replaces
            self.assertEqual([(c["name"], c["values"]["saturation"]) for c in p.custom], [("my look", 160)])
            for bad in ("", "   ", "vivid 3"):
                with self.assertRaises(ValueError):
                    await p.save_preset(bad, {})
            p.preview = p.custom[0]
            s = await p.delete_preset("my look")
            self.assertEqual((s["previewing"], p.custom, s["look"]), (False, [], "Original"))
            s = await p.delete_preset("Vivid 1")  # built-in ones can't go
            self.assertIn("Vivid 1", [x["name"] for x in s["presets"]])
            for i in range(self.main.MAX_CUSTOM):
                await p.save_preset(f"Look {i}", {})
            with self.assertRaises(ValueError):
                await p.save_preset("One more", {})
        asyncio.run(go())

    def test_settings_from_an_older_version_load(self):
        os.makedirs(os.path.dirname(self.main.SETTINGS))
        with open(self.main.SETTINGS, "w") as f:
            f.write('{"enabled": true, "base": {"saturation": 150, "contrast": 20, "game_boy": 1}, "games": {}}')

        async def go():
            s = await self.plugin().get_state()
            self.assertEqual((s["values"]["saturation"], s["values"]["skin"], s["skipped"]), (150, 0, []))
            self.assertEqual(set(s["values"]), set(self.main.NEUTRAL))
        asyncio.run(go())

    def test_keeping_a_preview_saves_it(self):
        async def go():
            p = self.plugin()
            p.on_press("R4")
            await p.press_task
            s = await p.set_values("", p.values())
            self.assertEqual((s["previewing"], s["look"], p.base["saturation"]), (False, "Vivid 1", 115))
        asyncio.run(go())

    def test_name_is_sent_before_the_colours_load(self):
        async def go():
            p = self.plugin()
            order = []
            show, emit = self.main.show, self.main.decky.emit
            self.main.show = lambda v: order.append("colours") or show(v)

            async def spy(*args):
                order.append("name")
                await emit(*args)
            self.main.decky.emit = spy
            p.on_press("R4")
            await p.press_task
            self.assertEqual(order, ["name", "colours"])
            open(self.fail, "w").close()
            p.on_press("R4")
            await p.press_task
            self.assertEqual(order[2:], ["name", "colours", "name"])  # says it failed
        asyncio.run(go())

    def test_rapid_presses_end_on_the_last_look(self):
        async def go():
            p = self.plugin()
            for _ in range(3):
                p.on_press("R4")
                await asyncio.sleep(0.02)
            await p.press_task
            self.assertEqual((p.look_name(), self.events[-1][1]), ("Vivid 3", "Vivid 3"))
            self.assertEqual(p.shown, p.values())
        asyncio.run(go())

    def test_reconnects_and_reports_missing_controls(self):
        async def go():
            p = self.plugin()
            b = sys.modules["buttons"]
            b.SYS_HIDRAW, b.RETRY_SECONDS = os.path.join(self.tmp, "none"), 0.05
            self.assertFalse((await p.set_testing(True))["buttons_found"])
            self.fake_deck()
            await asyncio.sleep(0.2)
            self.assertTrue((await p.get_state())["buttons_found"])
            await p.set_enabled(False)
            self.assertFalse((await p.get_state())["testing"])
        asyncio.run(go())


if __name__ == "__main__":
    unittest.main()
