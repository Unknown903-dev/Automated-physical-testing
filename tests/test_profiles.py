import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import read_coordinates as app


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.original_profile_dir = app.PROFILE_DIR
        app.PROFILE_DIR = Path(self.temporary_directory.name)
        self.clicks = [{"x": 10.5, "y": 20.25, "time": 0.3}]

    def tearDown(self):
        app.PROFILE_DIR = self.original_profile_dir
        self.temporary_directory.cleanup()

    @patch.object(app, "get_main_display_size", return_value=(1920, 1080))
    def test_save_and_load_profile(self, _display_size):
        path = app.save_profile("bench test", self.clicks)
        profile = app.load_profile(path)

        self.assertEqual(path.name, "bench_test.json")
        self.assertEqual(profile["clicks"], self.clicks)
        self.assertEqual(profile["display"], {"width": 1920, "height": 1080})
        self.assertEqual(app.describe_profile(path), "bench_test (1 click)")

    def test_loads_profiles_from_original_version(self):
        path = app.PROFILE_DIR / "legacy.json"
        path.write_text(json.dumps({"name": "legacy", "clicks": self.clicks}))

        self.assertEqual(app.load_profile(path)["clicks"], self.clicks)

    @patch.object(app, "get_main_display_size", return_value=(0, 0))
    def test_omits_display_when_size_is_unavailable(self, _display_size):
        path = app.save_profile("headless", self.clicks)

        self.assertNotIn("display", app.load_profile(path))

    def test_rejects_invalid_profile(self):
        path = app.PROFILE_DIR / "broken.json"
        path.write_text('{"clicks": "not a list"}')

        with self.assertRaises(ValueError):
            app.load_profile(path)

    @patch.object(app, "get_main_display_size", return_value=(1280, 720))
    def test_detects_changed_display(self, _display_size):
        profile = {"display": {"width": 1920, "height": 1080}}

        self.assertTrue(app.display_changed(profile))
        self.assertFalse(app.display_changed({}))

    def test_default_playback_options_are_simple(self):
        with patch("builtins.input", return_value=""):
            self.assertEqual(app.playback_options(), (1, 1.0, 0.0))

    def test_custom_playback_options(self):
        with patch("builtins.input", side_effect=["c", "3", "2", "0.5"]):
            self.assertEqual(app.playback_options(), (3, 2.0, 0.5))

    @patch.object(app, "get_main_display_size", return_value=(1920, 1080))
    def test_renames_profile(self, _display_size):
        original = app.save_profile("original", self.clicks)
        profile = app.load_profile(original)

        with patch("builtins.input", return_value="renamed"):
            renamed = app.rename_profile(original, profile)

        self.assertFalse(original.exists())
        self.assertTrue(renamed.exists())
        self.assertEqual(app.load_profile(renamed)["name"], "renamed")

    @patch.object(app, "wait_or_escape", return_value=False)
    @patch.object(app, "click")
    def test_plays_click_sequence(self, mouse_click, _wait):
        self.assertTrue(app.play_clicks(self.clicks, speed=1.0))
        mouse_click.assert_called_once_with(10.5, 20.25)


if __name__ == "__main__":
    unittest.main()
