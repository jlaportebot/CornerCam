import json
import os
import tempfile
import unittest

from cornercam.model import Corner
from cornercam.settings import Settings, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "sub", "settings.json")
        self.addCleanup(self.dir.cleanup)

    def test_roundtrip(self):
        original = Settings(camera="Cam", corner="top-left", camera_percent=30, output_dir="C:/v")
        save_settings(original, self.path)
        self.assertEqual(load_settings(self.path), original)

    def test_missing_file_gives_defaults_with_an_output_dir(self):
        loaded = load_settings(self.path)
        self.assertTrue(loaded.output_dir)
        self.assertEqual(loaded.corner_enum(), Corner.BOTTOM_RIGHT)

    def test_corrupt_file_gives_defaults(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as handle:
            handle.write("{not json")
        self.assertEqual(load_settings(self.path).fps, 30)

    def test_unknown_keys_are_ignored_and_bad_corner_falls_back(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as handle:
            json.dump({"fps": 60, "future_option": 1, "corner": "middle"}, handle)
        loaded = load_settings(self.path)
        self.assertEqual(loaded.fps, 60)
        self.assertEqual(loaded.corner_enum(), Corner.BOTTOM_RIGHT)


if __name__ == "__main__":
    unittest.main()
