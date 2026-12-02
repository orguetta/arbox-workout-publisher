import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import build_payloads as b

CONFIG = {
    "box_category_id": 1,
    "workout_type_id": 7,
    "sections": {"strength": 10, "skill": 11, "technique": 12, "metcon": 13, "prep": 14},
}


class ReadingTests(unittest.TestCase):
    def test_extract_days_handles_braces_inside_strings(self):
        html = '<script>const DAYS = {"01-12": {"weekday": "Tue", "lines": ["a { b", "c } d"]}}; render();</script>'
        self.assertEqual(b.extract_days(html)["01-12"]["lines"], ["a { b", "c } d"])

    def test_plain_text_program(self):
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

    def test_title_year(self):
        self.assertEqual(b.title_year("<html><title>HYPR דצמבר 2026</title>"), 2026)
        self.assertIsNone(b.title_year("<html><title>HYPR</title>"))


class DateTests(unittest.TestCase):
    def test_program_that_crosses_the_year_end_with_a_title_year(self):
        keys = ["29-11", "30-11", "01-12", "07-12", "31-12", "01-01", "02-01"]
        dates = b.assign_dates(keys, hint_year=2026)
        self.assertEqual(dates["29-11"], "2026-11-29")
        self.assertEqual(dates["07-12"], "2026-12-07")
        self.assertEqual(dates["02-01"], "2027-01-02")

    def test_january_program_that_starts_in_december(self):
        keys = ["28-12", "29-12", "30-12", "01-01", "05-01", "12-01", "19-01", "31-01"]
        dates = b.assign_dates(keys, hint_year=2027)
        self.assertEqual(dates["28-12"], "2026-12-28")
        self.assertEqual(dates["31-01"], "2027-01-31")

    def test_without_a_year_the_closest_year_to_today_is_used(self):
        today = datetime.date(2026, 12, 20)
        dates = b.assign_dates(["28-12", "02-01"], today=today)
        self.assertEqual(dates, {"28-12": "2026-12-28", "02-01": "2027-01-02"})

    def test_single_month(self):
        self.assertEqual(b.assign_dates(["05-03"], hint_year=2027), {"05-03": "2027-03-05"})


class BuildTests(unittest.TestCase):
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

    def test_a_section_missing_in_arbox_is_reported(self):
        config = {**CONFIG, "sections": {**CONFIG["sections"], "prep": None}}
        days = {"10-12": {"lines": ["Prep:", "Practice power clean", "Metcon:", "20 Burpees"]}}
        payloads, _, problems, _ = b.build_all(days, config, {"10-12": "2026-12-10"}, "2026-12-01")
        self.assertEqual(payloads, {})
        self.assertIn("Prep", problems[0])

    def test_past_days_are_skipped(self):
        days = {
            "01-12": {"lines": ["Metcon:", "a"]},
            "09-12": {"lines": ["Metcon:", "b"]},
        }
        payloads, _, problems, skipped = b.build_all(
            days, CONFIG, {"01-12": "2026-12-01", "09-12": "2026-12-09"}, "2026-12-05"
        )
        self.assertEqual(list(payloads), ["2026-12-09"])
        self.assertEqual((problems, skipped), ([], 1))


class MainTests(unittest.TestCase):
    def run_main(self, program_text, config):
        tmp = tempfile.mkdtemp()
        program = os.path.join(tmp, "program.txt")
        with open(program, "w", encoding="utf-8") as f:
            f.write(program_text)
        cfg = os.path.join(tmp, "config.json")
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump(config, f)
        payloads = os.path.join(tmp, "payloads")
        os.makedirs(payloads)
        with open(os.path.join(payloads, "2020-01-01.json"), "w") as f:
            f.write("{}")  # a leftover from an earlier month
        argv = ["build_payloads.py", program, "--config", cfg, "--out", tmp, "--from", "2026-12-01", "--year", "2026"]
        with mock.patch.object(sys, "argv", argv):
            try:
                b.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, sorted(os.listdir(payloads))

    def test_a_clean_build_replaces_old_payloads(self):
        code, files = self.run_main("## 09-12 Wed\nMetcon:\n20 Burpees\n", CONFIG)
        self.assertEqual(code, 0)
        self.assertEqual(files, ["2026-12-09.json"])

    def test_a_problem_writes_nothing_and_clears_old_payloads(self):
        text = "## 09-12 Wed\nMetcon:\n20 Burpees\n## 10-12 Thu\nPractice:\nTurkish Get-Ups\nMetcon:\n10 Burpees\n"
        code, files = self.run_main(text, CONFIG)
        self.assertEqual(code, 2)
        self.assertEqual(files, [])


if __name__ == "__main__":
    unittest.main()
