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

    def test_scales_click_copy_without_changing_profile(self):
        clicks = [
            {"x": 960, "y": 540, "time": 1.0, "button": "right"},
        ]

        scaled = app.scale_clicks(clicks, (1920, 1080), (1280, 720))

        self.assertEqual((scaled[0]["x"], scaled[0]["y"]), (640.0, 360.0))
        self.assertEqual(scaled[0]["time"], 1.0)
        self.assertEqual(scaled[0]["button"], "right")
        self.assertEqual((clicks[0]["x"], clicks[0]["y"]), (960, 540))

    @patch.object(app, "get_main_display_size", return_value=(1280, 720))
    def test_offers_scaled_clicks_for_changed_display(self, _display_size):
        profile = {
            "display": {"width": 1920, "height": 1080},
            "clicks": [{"x": 960, "y": 540, "time": 0.5}],
        }

        with patch("builtins.input", return_value="s"):
            clicks = app.prepare_clicks_for_display(profile)

        self.assertEqual((clicks[0]["x"], clicks[0]["y"]), (640.0, 360.0))

    @patch.object(app, "get_main_display_size", return_value=(1280, 720))
    def test_can_cancel_changed_display_playback(self, _display_size):
        profile = {
            "display": {"width": 1920, "height": 1080},
            "clicks": self.clicks,
        }

        with patch("builtins.input", return_value="c"):
            self.assertIsNone(app.prepare_clicks_for_display(profile))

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

    @patch.object(app, "wait_for_playback_abort", return_value=False)
    @patch.object(app, "click")
    def test_plays_click_sequence(self, mouse_click, _wait):
        self.assertTrue(app.play_clicks(self.clicks, speed=1.0))
        mouse_click.assert_called_once_with(10.5, 20.25, button="left")

    @patch.object(app, "wait_for_playback_abort", return_value=False)
    @patch.object(app, "click")
    def test_plays_right_click(self, mouse_click, _wait):
        clicks = [{"x": 5, "y": 6, "time": 0.1, "button": "right"}]

        self.assertTrue(app.play_clicks(clicks, speed=1.0))

        mouse_click.assert_called_once_with(5.0, 6.0, button="right")

    @patch.object(app, "get_mouse_location", return_value=(130.0, 100.0))
    @patch.object(app, "is_key_down", return_value=False)
    def test_mouse_movement_aborts_playback_wait(self, _key_down, _mouse_location):
        self.assertTrue(app.wait_for_playback_abort(1.0, (100.0, 100.0)))

    @patch.object(app, "wait_for_playback_abort", return_value=True)
    @patch.object(app, "click")
    def test_mouse_abort_prevents_next_click(self, mouse_click, _wait):
        self.assertFalse(app.play_clicks(self.clicks, speed=1.0))
        mouse_click.assert_not_called()

    @patch.object(app.time, "sleep")
    @patch.object(app, "get_mouse_location", return_value=(12.0, 34.0))
    @patch.object(
        app,
        "is_mouse_button_down",
        side_effect=[False, False, False, True, False, False],
    )
    @patch.object(app, "is_key_down", side_effect=[False, False, True])
    def test_records_right_click(
        self, _key_down, _button_down, _mouse_location, _sleep
    ):
        clicks = app.record_clicks()

        self.assertEqual(len(clicks), 1)
        self.assertEqual(clicks[0]["button"], "right")
        self.assertEqual((clicks[0]["x"], clicks[0]["y"]), (12.0, 34.0))

    def test_rejects_unsupported_mouse_button(self):
        path = app.PROFILE_DIR / "unsupported.json"
        path.write_text(
            json.dumps(
                {"clicks": [{"x": 1, "y": 2, "time": 0.1, "button": "middle"}]}
            )
        )

        with self.assertRaises(ValueError):
            app.load_profile(path)

    @patch.object(app, "get_main_display_size", return_value=(1920, 1080))
    def test_records_completed_and_cancelled_runs(self, _display_size):
        path = app.save_profile("history", self.clicks)
        profile = app.load_profile(path)

        app.record_run_result(path, profile, "completed")
        app.record_run_result(path, profile, "completed")
        app.record_run_result(path, profile, "cancelled")

        history = app.load_profile(path)["run_history"]
        self.assertEqual(history["attempts"], 3)
        self.assertEqual(history["completed"], 2)
        self.assertEqual(history["cancelled"], 1)
        self.assertEqual(history["last_status"], "cancelled")
        self.assertIn("last_run_at", history)

    def test_rejects_invalid_run_history(self):
        path = app.PROFILE_DIR / "bad_history.json"
        path.write_text(json.dumps({"clicks": self.clicks, "run_history": []}))

        with self.assertRaises(ValueError):
            app.load_profile(path)

    def test_rejects_unknown_run_result(self):
        with self.assertRaises(ValueError):
            app.record_run_result(Path("unused.json"), {}, "unknown")

    @patch.object(app, "get_main_display_size", return_value=(1920, 1080))
    def test_completed_playback_updates_history(self, _display_size):
        path = app.save_profile("completed", self.clicks)

        with (
            patch.object(app, "choose_profile", return_value=path),
            patch.object(app, "display_changed", return_value=False),
            patch.object(app, "playback_options", return_value=(1, 1.0, 0.0)),
            patch.object(app, "wait_or_escape", return_value=False),
            patch.object(app, "play_clicks", return_value=True),
        ):
            app.run_profile()

        history = app.load_profile(path)["run_history"]
        self.assertEqual(history["completed"], 1)
        self.assertEqual(history["attempts"], 1)

    @patch.object(app, "get_main_display_size", return_value=(1920, 1080))
    def test_cancelled_playback_updates_history(self, _display_size):
        path = app.save_profile("cancelled", self.clicks)

        with (
            patch.object(app, "choose_profile", return_value=path),
            patch.object(app, "display_changed", return_value=False),
            patch.object(app, "playback_options", return_value=(1, 1.0, 0.0)),
            patch.object(app, "wait_or_escape", return_value=False),
            patch.object(app, "play_clicks", return_value=False),
        ):
            app.run_profile()

        history = app.load_profile(path)["run_history"]
        self.assertEqual(history["cancelled"], 1)
        self.assertEqual(history["attempts"], 1)

    def test_moves_click_and_preserves_step_delays(self):
        clicks = [
            {"x": 1, "y": 1, "time": 1.0},
            {"x": 2, "y": 2, "time": 1.5},
            {"x": 3, "y": 3, "time": 3.0},
        ]

        app.move_click(clicks, source=2, destination=0)

        self.assertEqual([item["x"] for item in clicks], [3, 1, 2])
        self.assertEqual([item["time"] for item in clicks], [1.5, 2.5, 3.0])

    def test_deletes_click_and_preserves_remaining_delays(self):
        clicks = [
            {"x": 1, "y": 1, "time": 1.0},
            {"x": 2, "y": 2, "time": 1.5},
            {"x": 3, "y": 3, "time": 3.0},
        ]

        app.delete_click(clicks, position=1)

        self.assertEqual([item["x"] for item in clicks], [1, 3])
        self.assertEqual([item["time"] for item in clicks], [1.0, 2.5])

    def test_untimed_legacy_clicks_receive_safe_delays(self):
        clicks = [{"x": 1, "y": 1}, {"x": 2, "y": 2}]

        self.assertEqual(app.click_delays(clicks), [0.05, 0.05])

    @patch.object(app, "get_main_display_size", return_value=(1920, 1080))
    def test_step_editor_moves_and_saves_click(self, _display_size):
        clicks = [
            {"x": 1, "y": 1, "time": 0.5},
            {"x": 2, "y": 2, "time": 1.0},
        ]
        path = app.save_profile("editable", clicks)
        profile = app.load_profile(path)

        with patch("builtins.input", side_effect=["m", "2", "1", "b"]):
            app.edit_profile_steps(path, profile)

        saved_profile = app.load_profile(path)
        self.assertEqual([item["x"] for item in saved_profile["clicks"]], [2, 1])
        self.assertIn("updated_at", saved_profile)

    @patch.object(app, "wait_or_escape", return_value=False)
    @patch.object(app, "click")
    def test_previews_selected_right_click(self, mouse_click, _wait):
        profile = {
            "clicks": [
                {"x": 5, "y": 6, "time": 0.2, "button": "right"},
            ]
        }

        self.assertTrue(app.preview_step(profile, 0))

        mouse_click.assert_called_once_with(5.0, 6.0, button="right")
        self.assertNotIn("run_history", profile)

    @patch.object(app, "wait_or_escape", return_value=True)
    @patch.object(app, "click")
    def test_can_cancel_step_preview(self, mouse_click, _wait):
        profile = {"clicks": self.clicks}

        self.assertFalse(app.preview_step(profile, 0))

        mouse_click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
