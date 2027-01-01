"""The window's behaviour around starting, stopping, failing and closing."""

import os
import time
import unittest
from unittest import mock

from cornercam.recorder import RecorderError

from .helpers import ffmpeg_or_none

HAS_DISPLAY = bool(os.environ.get("DISPLAY")) or os.name == "nt"
WAIT_SECONDS = 5


class FakeRecorder:
    def __init__(self):
        self.is_recording = False
        self.has_died = False
        self.elapsed_seconds = 0.0
        self.stops = 0
        self.stop_error = ""
        self.saved_path = "take.mp4"

    def start(self, _config, _folder):
        self.is_recording = True
        return "take.mp4"

    def stop(self):
        self.stops += 1
        self.is_recording = self.has_died = False
        if self.stop_error:
            raise RecorderError(self.stop_error)
        return self.saved_path

    def log_text(self):
        return "Error during demuxing: I/O error"


@unittest.skipUnless(HAS_DISPLAY and ffmpeg_or_none(), "needs a display and ffmpeg")
class WindowFlowTests(unittest.TestCase):
    def setUp(self):
        from cornercam.gui import CornerCamApp

        patches = [
            mock.patch.dict(os.environ, {"CORNERCAM_FFMPEG": ffmpeg_or_none()}),
            mock.patch("cornercam.gui.save_settings"),
            mock.patch("cornercam.tasks.preflight", lambda _ffmpeg, config: config),
            mock.patch("cornercam.gui.messagebox"),
        ]
        mocks = [patch.start() for patch in patches]
        self.addCleanup(mock.patch.stopall)
        self.save_settings, self.messages = mocks[1], mocks[3]
        self.app = CornerCamApp()
        self.recorder = self.app.recorder = FakeRecorder()
        self.destroyed = False
        real_destroy = self.app.destroy

        def destroy():
            self.destroyed = True
            real_destroy()

        self.app.destroy = destroy
        self.addCleanup(lambda: None if self.destroyed else real_destroy())
        self.app.minimize_var.set(False)

    def wait_for(self, done):
        deadline = time.monotonic() + WAIT_SECONDS
        while not done() and time.monotonic() < deadline:
            self.app.update()
            time.sleep(0.02)
        self.assertTrue(done())

    def start(self):
        self.app._toggle()
        self.wait_for(lambda: self.app.state_name == "recording")

    def disabled(self, widget) -> bool:
        return widget.instate(["disabled"])

    def test_controls_are_locked_while_recording_and_restored_after(self):
        self.start()
        self.assertTrue(self.disabled(self.app.camera_box))
        self.assertFalse(self.disabled(self.app.record_button))
        self.app._toggle()
        self.wait_for(lambda: self.app.state_name == "idle")
        self.assertFalse(self.disabled(self.app.camera_box))
        self.assertIn("take.mp4", self.app.status_var.get())

    def test_ffmpeg_dying_stops_the_recording_and_says_why(self):
        self.start()
        self.recorder.has_died = True
        self.wait_for(lambda: self.app.state_name == "idle")
        self.assertEqual(self.recorder.stops, 1)
        message = self.messages.showerror.call_args[0][1]
        self.assertIn("unplugged", message)
        self.assertIn("take.mp4", message)

    def test_kept_mkv_is_explained(self):
        self.recorder.saved_path = "take.mkv"
        self.start()
        self.app._toggle()
        self.wait_for(lambda: self.app.state_name == "idle")
        self.assertIn("MKV", self.app.status_var.get())

    def test_close_while_starting_stops_the_recording_before_closing(self):
        self.app._toggle()
        self.app._on_close()
        self.assertFalse(self.destroyed)
        deadline = time.monotonic() + WAIT_SECONDS
        while not self.destroyed and time.monotonic() < deadline:
            self.app.update()
            time.sleep(0.02)
        self.assertTrue(self.destroyed)
        self.assertEqual(self.recorder.stops, 1)
        self.assertFalse(self.recorder.is_recording)

    def test_close_still_works_when_saving_and_settings_both_fail(self):
        self.save_settings.side_effect = OSError("read only")
        self.recorder.stop_error = "no video was written"
        self.start()
        self.messages.askyesno.return_value = True
        self.app._on_close()
        deadline = time.monotonic() + WAIT_SECONDS
        while not self.destroyed and time.monotonic() < deadline:
            self.app.update()
            time.sleep(0.02)
        self.assertTrue(self.destroyed)

    def test_preview_blocks_a_second_action_until_done(self):
        with mock.patch("cornercam.tasks.render_preview", side_effect=RecorderError("nope")):
            self.app._start_preview()
            self.assertTrue(self.disabled(self.app.record_button))
            self.wait_for(lambda: self.app.state_name == "idle")

    def test_open_folder_failure_shows_a_message(self):
        with mock.patch("cornercam.gui.os.makedirs", side_effect=OSError("denied")):
            self.app._open_folder()
        self.assertIn("denied", self.messages.showerror.call_args[0][1])


class StartupTests(unittest.TestCase):
    def test_missing_ffmpeg_shows_a_message_instead_of_crashing(self):
        from cornercam import gui
        from cornercam.ffmpeg_locator import FfmpegNotFoundError

        with (
            mock.patch("cornercam.gui.CornerCamApp", side_effect=FfmpegNotFoundError("ffmpeg was not found")),
            mock.patch("cornercam.gui.show_startup_error") as show,
        ):
            self.assertEqual(gui.main(), 1)
        self.assertIn("ffmpeg was not found", show.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
