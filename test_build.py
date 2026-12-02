import unittest

import build_payloads as b

CONFIG = {
    "box_category_id": 1,
    "workout_type_id": 7,
    "sections": {"strength": 10, "skill": 11, "technique": 12, "metcon": 13, "prep": 14},
    "program_start": "2026-11-29",
}


class BuildTests(unittest.TestCase):
    def test_extract_days_handles_braces_inside_strings(self):
        html = '<script>const DAYS = {"01-12": {"weekday": "Tue", "lines": ["a { b", "c } d"]}}; render();</script>'
        self.assertEqual(b.extract_days(html)["01-12"]["lines"], ["a { b", "c } d"])

    def test_plain_text_program_matches_the_json_form(self):
        text = "## 7-12 Monday\nStrength:\nEvery 2:30 x 5\n\nMetcon:\nFor Time:\n## 08-12\nMetcon:\n10 Burpees\n"
        days = b.parse_text(text)
        self.assertEqual(
            days["07-12"], {"weekday": "Monday", "lines": ["Strength:", "Every 2:30 x 5", "Metcon:", "For Time:"]}
        )
        self.assertEqual(days["08-12"]["lines"], ["Metcon:", "10 Burpees"])

    def test_plain_text_rejects_text_before_the_first_heading_and_empty_files(self):
        with self.assertRaises(ValueError):
            b.parse_text("Strength:\n## 07-12\nMetcon:")
        with self.assertRaises(ValueError):
            b.parse_text("nothing here")

    def test_year_rolls_over_after_december(self):
        self.assertEqual(b.to_iso("07-12", "2026-11-29"), "2026-12-07")
        self.assertEqual(b.to_iso("02-01", "2026-11-29"), "2027-01-02")

    def test_strength_and_metcon_split_and_coach_blocks_dropped(self):
        lines = [
            "Strength:", "Every 2:30 x 5", "5 Bench Press",
            "Metcon:", "For Time:", "20 Burpees",
            "Stimulus:", "- fast", "Notes:", "- coach only", "Scaling:", "10 Burpees",
        ]
        payload, kinds = b.build_payload("15-12", {"lines": lines}, CONFIG, "2026-12-15")
        self.assertEqual(kinds, ["strength", "metcon"])
        self.assertEqual([w["section_id"] for w in payload["workouts"]], [10, 13])
        metcon = payload["workouts"][1]["comment"]
        self.assertNotIn("coach only", metcon)
        self.assertNotIn("Notes:", metcon)
        self.assertEqual(metcon, "For Time:\n20 Burpees\n\nScaling:\n10 Burpees\n\nStimulus:\n\n- fast")

    def test_day_without_header_is_one_metcon(self):
        payload, kinds = b.build_payload(
            "11-12", {"lines": ["30:00 AMRAP with partner:", "10 Burpees"]}, CONFIG, "2026-12-11"
        )
        self.assertEqual(kinds, ["metcon"])
        self.assertIn("30:00 AMRAP", payload["workouts"][0]["comment"])

    def test_partner_metcon_header_is_kept(self):
        payload, kinds = b.build_payload(
            "25-12", {"lines": ["Partner Metcon:", "On a 25:00 clock", "Stimulus:", "- go"]}, CONFIG, "2026-12-25"
        )
        self.assertEqual(kinds, ["metcon"])
        self.assertTrue(payload["workouts"][0]["comment"].startswith("Partner Metcon:"))

    def test_practice_classification(self):
        self.assertEqual(b.classify_practice(["BMU Practice", "- Kip Swings"]), "skill")
        self.assertEqual(b.classify_practice(["Every 1:15 x 6", "1 Complex"]), "technique")
        self.assertEqual(b.classify_practice(["Strict TTB", "Strict HSPU"]), "skill")
        self.assertIsNone(b.classify_practice(["Turkish Get-Ups"]))

    def test_ambiguous_practice_needs_a_decision_or_an_override(self):
        day = {"lines": ["Practice:", "Turkish Get-Ups", "Metcon:", "20 Burpees"]}
        with self.assertRaises(b.AmbiguousPractice):
            b.build_payload("05-12", day, CONFIG, "2026-12-05")
        config = {**CONFIG, "practice_overrides": {"05-12": "skill"}}
        _, kinds = b.build_payload("05-12", day, config, "2026-12-05")
        self.assertEqual(kinds, ["skill", "metcon"])


if __name__ == "__main__":
    unittest.main()
