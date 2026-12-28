import itertools
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from color_engine import CONTROLS, NEUTRAL, PRESETS, build_cube, clean_values, make_transform

STEPS = [i / 16 for i in range(17)]
# Every control alone at each end, every preset, then a fixed random mix of extremes.
_pick = random.Random(1)
EXTREMES = ([{name: end} for name, spec in CONTROLS.items() for end in spec[:2]]
            + [p["values"] for p in PRESETS]
            + [{name: _pick.choice(spec) for name, spec in CONTROLS.items()} for _ in range(1500)])
SKIN = [(.95, .80, .72), (.85, .65, .55), (.65, .46, .36), (.45, .30, .22), (.30, .19, .14)]


def luma(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


class Engine(unittest.TestCase):
    def test_neutral_changes_nothing(self):
        f = make_transform(NEUTRAL)
        for c in itertools.product(STEPS, repeat=3):
            for a, b in zip(c, f(*c)):
                self.assertAlmostEqual(a, b, places=9)

    def test_every_extreme_stays_valid_and_black_stays_black(self):
        for v in EXTREMES:
            f = make_transform(v)
            self.assertEqual(f(0, 0, 0), (0, 0, 0))
            for c in itertools.product((0, .01, .5, 1), repeat=3):
                self.assertTrue(all(0 <= x <= 1 for x in f(*c)), (v, c, f(*c)))

    def test_grey_ramp_never_reverses(self):
        for v in EXTREMES:
            f = make_transform(v)
            ramp = [luma(f(x / 100, x / 100, x / 100)) for x in range(101)]
            self.assertTrue(all(b >= a - 1e-9 for a, b in zip(ramp, ramp[1:])), v)

    def test_saturation_keeps_greys_grey(self):
        f = make_transform({"saturation": 200, "vibrance": 100})
        for x in STEPS:
            self.assertLess(max(f(x, x, x)) - min(f(x, x, x)), 1e-9)

    def test_vivid_shades_stay_distinct_at_max(self):
        f = make_transform({"saturation": 200, "vibrance": 100})
        reds = [f(0.9, x, x)[1] for x in (0.1, 0.15, 0.2, 0.25, 0.3)]
        self.assertTrue(all(b - a > 0.0005 for a, b in zip(reds, reds[1:])), reds)

    def test_vibrance_favours_muted(self):
        f = make_transform({"vibrance": 60})
        gain = lambda c: (max(f(*c)) - min(f(*c))) / (max(c) - min(c))
        self.assertGreater(gain((.5, .45, .4)), gain((.6, .2, .2)))

    def test_directions(self):
        grey = lambda **v: make_transform(v)(.4, .4, .4)
        self.assertGreater(grey(brightness=50)[0], .4)
        self.assertLess(grey(brightness=-50)[0], .4)
        self.assertGreater(grey(gamma=50)[0], .4)
        self.assertLess(grey(contrast=50)[0], .4)
        self.assertGreater(grey(temperature=50)[0], grey(temperature=50)[2])
        self.assertLess(grey(temperature=-50)[0], grey(temperature=-50)[2])
        self.assertEqual(make_transform({"brightness": 100})(1, 1, 1), (1, 1, 1))

    def test_skin_protection(self):
        sat = lambda c: (max(c) - min(c)) / max(c)
        for boost in ({"saturation": 180}, {"contrast": 40, "gamma": -20}, {"reds": 80, "vibrance": 50}):
            plain, safe = make_transform(boost), make_transform({**boost, "skin": 100})
            for c in SKIN:
                self.assertLess(abs(sat(safe(*c)) - sat(c)), .06, (boost, c))
                self.assertGreater(sat(plain(*c)), sat(safe(*c)))
            for c in ((.2, .5, .8), (.3, .6, .2), (.7, .2, .6), (1, .45, .02)):
                for a, b in zip(plain(*c), safe(*c)):
                    self.assertAlmostEqual(a, b, places=9)

    def test_each_colour_slider_moves_its_own_colour(self):
        chroma = lambda c: max(c) - min(c)
        colours = {"reds": (.6, .3, .3), "greens": (.3, .6, .3), "blues": (.3, .3, .6)}
        for name in colours:
            up, down = make_transform({name: 60}), make_transform({name: -60})
            for other, c in colours.items():
                if other == name:
                    self.assertGreater(chroma(up(*c)), chroma(c) * 1.2)
                    self.assertLess(chroma(down(*c)), chroma(c) * .6)
                else:
                    self.assertAlmostEqual(chroma(up(*c)), chroma(c), places=9)

    def test_shadow_lift_leaves_the_rest(self):
        f = make_transform({"shadows": 60})
        self.assertGreater(f(.1, .1, .1)[0], .16)
        self.assertLess(f(.6, .6, .6)[0], .63)
        self.assertEqual(f(1, 1, 1), (1, 1, 1))

    def test_teal_and_orange(self):
        f = make_transform({"shadow_tint": -65, "highlight_tint": 45})
        dark, light = f(.15, .15, .15), f(.85, .85, .85)
        self.assertGreater(dark[2], dark[0])
        self.assertGreater(light[0], light[2])
        self.assertAlmostEqual(luma(dark), .15, delta=.01)

    def test_noir_has_no_colour(self):
        noir = next(p for p in PRESETS if p["name"] == "Noir")
        c = make_transform(noir["values"])(.8, .2, .4)
        self.assertLess(max(c) - min(c), 1e-9)

    def test_no_sudden_jumps(self):
        """Neighbouring colours must stay neighbours, or gradients show bands."""
        for p in PRESETS:
            f = make_transform(p["values"])
            for c in itertools.product((.1, .3, .5, .7, .9), repeat=3):
                for axis in range(3):
                    d = list(c)
                    d[axis] += .005
                    self.assertLess(max(abs(a - b) for a, b in zip(f(*c), f(*d))), .03, (p["name"], c))

    def test_vivid_levels_step_up(self):
        def colour(p):
            c = make_transform(p["values"])(.35, .45, .5)
            return max(c) - min(c)
        levels = [colour(p) for p in PRESETS if p["name"] == "Original" or p["name"].startswith("Vivid")]
        self.assertEqual(len(levels), 6)
        self.assertTrue(all(b > a * 1.05 for a, b in zip(levels, levels[1:])), levels)

    def test_vivid_keeps_shadow_detail(self):
        for p in PRESETS:
            if p["name"].startswith("Vivid"):
                f = make_transform(p["values"])
                near_black, dark = f(.05, .05, .05)[0], f(.2, .2, .2)[0]
                self.assertGreater(near_black, .03, p["name"])
                self.assertGreater(dark - near_black, .15 * .75, p["name"])

    def test_presets_sit_on_slider_steps(self):
        for p in PRESETS:
            self.assertEqual(p["values"], clean_values(p["values"]))
            self.assertTrue(all(v % 5 == 0 for v in p["values"].values()))

    def test_bad_values(self):
        self.assertEqual(clean_values(None), NEUTRAL)
        self.assertEqual(clean_values({"saturation": 9999})["saturation"], 200)
        self.assertEqual(clean_values({"gamma": "x", "contrast": float("inf")}), NEUTRAL)

    def test_cube_format(self):
        lines = build_cube({"saturation": 0}, 3).splitlines()
        self.assertEqual(lines[1], "LUT_3D_SIZE 3")
        self.assertEqual(len(lines), 2 + 27)
        self.assertEqual(lines[2 + 2], "0.21260 0.21260 0.21260")  # red first
        self.assertEqual(lines[2 + 18], "0.07220 0.07220 0.07220")  # blue last


if __name__ == "__main__":
    unittest.main()
