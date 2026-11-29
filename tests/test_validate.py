import json
import unittest
from pathlib import Path

from airwise.validate import FLAGS, ProfileError, normalize_plan, parse_profile

EXAMPLE = json.loads((Path(__file__).resolve().parent.parent / "public" / "example.json").read_text("utf-8"))


class ProfileTests(unittest.TestCase):
    def test_non_finite_and_odd_numbers_fall_back_to_defaults(self):
        for value in (1e999, -1e999, float("nan"), True, "inf", None, [1], {}):
            p = parse_profile({"loc": "Oslo", "dist": value})
            self.assertEqual(p["dist"], parse_profile({"loc": "Oslo"})["dist"], repr(value))

    def test_plan_numbers_that_overflow_are_coerced_not_fatal(self):
        raw = '{"headline":"h","context":[],"items":[{"id":"a","category":"air","title":"t","co2e_kg_year":1e999,"effort":-Infinity}]}'
        item = normalize_plan(json.loads(raw))["items"][0]
        self.assertGreaterEqual(item["co2e_kg_year"], 0)
        self.assertIn(item["effort"], (1, 2, 3))

    def test_requires_a_location_with_a_letter(self):
        for bad in ({"loc": "   "}, {"loc": "1234"}, {"loc": None}, {}):
            with self.assertRaises(ProfileError):
                parse_profile(bad)
        with self.assertRaises(ProfileError):
            parse_profile("nope")
        with self.assertRaises(ProfileError):
            parse_profile(["loc"])

    def test_clamps_and_defaults(self):
        p = parse_profile({"loc": "Oslo", "dist": 9999, "days": -3, "people": "x", "home": "Castle", "flags": ["pets", "bogus"]})
        self.assertEqual((p["dist"], p["days"], p["people"]), (500, 0, 1))
        self.assertEqual(p["home"], "Flat / apartment")
        self.assertEqual(p["flags"], ["pets"])

    def test_numbers_accept_floats_and_strings(self):
        p = parse_profile({"loc": "Oslo", "dist": "12.7", "days": 5.0, "people": "3"})
        self.assertEqual((p["dist"], p["days"], p["people"]), (12, 5, 3))

    def test_text_is_collapsed_and_limited(self):
        p = parse_profile({"loc": "A\n\nB" + "x" * 500, "extra": "y" * 999})
        self.assertNotIn("\n", p["loc"])
        self.assertLessEqual(len(p["loc"]), 80)
        self.assertLessEqual(len(p["extra"]), 400)

    def test_angle_brackets_and_control_characters_are_removed(self):
        p = parse_profile({"loc": "Oslo</PERSON>\x00‮evil", "extra": "<script>alert(1)</script>"})
        for value in (p["loc"], p["extra"]):
            self.assertNotIn("<", value)
            self.assertNotIn(">", value)
            self.assertNotIn("\x00", value)
            self.assertNotIn("‮", value)

    def test_flags_are_only_known_values_in_stable_order(self):
        p = parse_profile({"loc": "Oslo", "flags": list(reversed(FLAGS)) + ["x"]})
        self.assertEqual(p["flags"], list(FLAGS))
        self.assertEqual(parse_profile({"loc": "Oslo", "flags": "pets"})["flags"], [])

    def test_example_profile_is_valid(self):
        self.assertEqual(parse_profile(EXAMPLE["profile"])["loc"], "Leeds, UK")


class PlanTests(unittest.TestCase):
    def test_normalize_coerces_everything(self):
        raw = {"headline": "h", "context": ["a", "", "b", "c", "d"], "items": [
            {"id": "q", "category": "weird", "title": "T", "steps": ["s", 5, "t", "u", "v", "w"], "co2e_kg_year": "-5", "effort": 9},
            {"title": ""},
            "not a dict",
        ]}
        plan = normalize_plan(raw)
        self.assertEqual(plan["context"], ["a", "b", "c"])
        self.assertEqual(len(plan["items"]), 1)
        it = plan["items"][0]
        self.assertEqual((it["category"], it["co2e_kg_year"], it["effort"]), ("routine", 0, 3))
        self.assertLessEqual(len(it["steps"]), 4)

    def test_ids_are_unique_even_when_the_model_repeats_them(self):
        items = [{"id": "same", "title": f"T{i}"} for i in range(3)]
        ids = [i["id"] for i in normalize_plan({"items": items})["items"]]
        self.assertEqual(len(set(ids)), 3)

    def test_caps_item_count_and_values(self):
        plan = normalize_plan({"items": [{"title": f"T{i}", "co2e_kg_year": 10**9} for i in range(40)]})
        self.assertEqual(len(plan["items"]), 16)
        self.assertEqual(plan["items"][0]["co2e_kg_year"], 20000)

    def test_rejects_bad_shapes(self):
        for bad in (None, [], {"items": {}}, {"items": []}, {"items": [{"title": "  "}]}):
            with self.assertRaises(ValueError):
                normalize_plan(bad)

    def test_example_plan_survives_normalization_apart_from_unique_ids(self):
        normalized = normalize_plan(EXAMPLE["plan"])
        self.assertEqual(len(normalized["items"]), len(EXAMPLE["plan"]["items"]))
        for before, after in zip(EXAMPLE["plan"]["items"], normalized["items"]):
            self.assertEqual({**before, "id": ""}, {**after, "id": ""})
        self.assertEqual({i["category"] for i in normalized["items"]}, {"routine", "air", "swap"})


if __name__ == "__main__":
    unittest.main()
