import os
import stat
import tempfile
import unittest
from unittest import mock

import arbox
import configure as c

SECTIONS = [
    {"id": 1, "name": "Metcon", "active": 0},
    {"id": 2, "name": "Skill", "active": 0},
    {"id": 3, "name": "Technique", "active": 0},
    {"id": 4, "name": "Strength", "active": 0},
    {"id": 5, "name": "Warm Up", "active": 0},
    {"id": 6, "name": "Prep", "active": 1},
]
TYPES = [{"id": 4, "name": "EMOM"}, {"id": 7, "name": "General"}]
CATEGORIES = [
    {"box_category_id": 100, "name": "WOD", "type": "Group class"},
    {"box_category_id": 101, "name": "Personal", "type": "Appointments"},
    {"box_category_id": 102, "name": "Open gym", "type": "Group class"},
]


class MapCatalogTests(unittest.TestCase):
    def test_everything_is_matched_by_name(self):
        config, problems = c.map_catalog(SECTIONS, TYPES, CATEGORIES)
        self.assertEqual(problems, [])
        self.assertEqual(config["sections"], {"strength": 4, "skill": 2, "technique": 3, "metcon": 1, "prep": 6})
        self.assertEqual(config["workout_type_id"], 7)
        self.assertEqual(config["box_category_id"], 100)

    def test_names_match_ignoring_case_and_spaces(self):
        sections = [{"id": 9, "name": " METCON "}]
        config, _ = c.map_catalog(sections, TYPES, CATEGORIES)
        self.assertEqual(config["sections"]["metcon"], 9)

    def test_missing_section_and_type_are_reported(self):
        sections = [s for s in SECTIONS if s["name"] != "Prep"]
        config, problems = c.map_catalog(sections, [{"id": 4, "name": "EMOM"}], CATEGORIES)
        self.assertIsNone(config["sections"]["prep"])
        self.assertIsNone(config["workout_type_id"])
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("Prep" in p for p in problems))
        self.assertTrue(any("General" in p for p in problems))

    def test_several_group_classes_without_a_wod_need_a_choice(self):
        categories = [
            {"box_category_id": 1, "name": "Morning", "type": "Group class"},
            {"box_category_id": 2, "name": "Evening", "type": "Group class"},
        ]
        config, problems = c.map_catalog(SECTIONS, TYPES, categories)
        self.assertIsNone(config["box_category_id"])
        self.assertIn("--box-category-id", problems[0])
        config, problems = c.map_catalog(SECTIONS, TYPES, categories, box_category_id=2)
        self.assertEqual((config["box_category_id"], problems), (2, []))

    def test_an_unknown_class_id_is_reported(self):
        _, problems = c.map_catalog(SECTIONS, TYPES, CATEGORIES, box_category_id=999)
        self.assertIn("999", problems[0])


class KeyStorageTests(unittest.TestCase):
    def test_environment_variable_wins_over_the_saved_file(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"ARBOX_PUBLISHER_HOME": home}, clear=False):
                os.environ.pop("ARBOX_API_KEY", None)
                self.assertIsNone(arbox.load_key())
                path = arbox.save_key("file-key")
                self.assertEqual(arbox.load_key(), "file-key")
                with mock.patch.dict(os.environ, {"ARBOX_API_KEY": "env-key"}):
                    self.assertEqual(arbox.load_key(), "env-key")
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
