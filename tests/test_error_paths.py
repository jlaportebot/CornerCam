"""Recording failures: unwritable folder, ffmpeg dying, remux problems, bad settings."""

import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from cornercam.failures import explain_failure
from cornercam.model import Device, RecordingConfig
from cornercam.recorder import Recorder, RecorderError, render_preview
from cornercam.settings import load_settings

from .helpers import SCREEN, LavfiBackend, ffmpeg_or_none

FFMPEG = ffmpeg_or_none()
CONFIG = RecordingConfig(area=SCREEN, fps=15)
RECORD_SECONDS = 3.0


@unittest.skipIf(FFMPEG is None, "no ffmpeg available")
class RecorderFailureTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.recorder = Recorder(FFMPEG, LavfiBackend())

    def start(self) -> str:
        path = self.recorder.start(CONFIG, self.dir.name)
        time.sleep(RECORD_SECONDS)
        return path

    def test_folder_that_cannot_be_created_raises_recorder_error(self):
        blocker = os.path.join(self.dir.name, "file")
        with open(blocker, "w"):
            pass
        with self.assertRaises(RecorderError) as caught:
            self.recorder.start(CONFIG, os.path.join(blocker, "sub"))
        self.assertIn("folder", str(caught.exception))
        self.assertFalse(self.recorder.is_recording)

    def test_missing_ffmpeg_binary_raises_recorder_error(self):
        recorder = Recorder(os.path.join(self.dir.name, "no-ffmpeg"), LavfiBackend())
        with self.assertRaises(RecorderError):
            recorder.start(CONFIG, self.dir.name)
        with self.assertRaises(RecorderError):
            render_preview(recorder._ffmpeg, CONFIG, os.path.join(self.dir.name, "p.png"), LavfiBackend())

    def test_ffmpeg_dying_is_noticed_and_the_take_is_salvaged(self):
        self.start()
        self.assertFalse(self.recorder.has_died)
        self.recorder._process.kill()
        self.recorder._process.wait()
        self.assertTrue(self.recorder.has_died)
        path = self.recorder.stop()
        self.assertTrue(os.path.getsize(path) > 0)
        self.assertFalse(self.recorder.is_recording)

    def test_failed_remux_keeps_the_mkv_and_removes_the_partial_mp4(self):
        self.start()

        def broken_remux(command, **_kwargs):
            with open(command[-1], "wb") as partial:
                partial.write(b"half")
            return subprocess.CompletedProcess(command, 1)

        with mock.patch("cornercam.recorder.subprocess.run", broken_remux):
            path = self.recorder.stop()
        self.assertTrue(path.endswith(".mkv"))
        self.assertEqual(os.listdir(self.dir.name), [os.path.basename(path)])

    def test_remux_that_cannot_start_keeps_the_mkv(self):
        self.start()
        with mock.patch("cornercam.recorder.subprocess.run", side_effect=OSError("boom")):
            self.assertTrue(self.recorder.stop().endswith(".mkv"))

    def test_empty_recording_leaves_no_stray_file(self):
        self.start()
        open_size = mock.patch("cornercam.recorder.os.path.getsize", return_value=0)
        with open_size, self.assertRaises(RecorderError):
            self.recorder.stop()
        self.assertEqual(os.listdir(self.dir.name), [])


class MessageTests(unittest.TestCase):
    def test_known_ffmpeg_errors_are_explained(self):
        self.assertIn("disk is full", explain_failure("av_write_frame: No space left on device"))
        self.assertIn("did not allow", explain_failure("x.mkv: Permission denied"))
        self.assertIn("unplugged", explain_failure("Error during demuxing: I/O error"))
        self.assertEqual(explain_failure("something else"), "")


class SettingsRobustnessTests(unittest.TestCase):
    def load(self, text: bytes):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            with open(path, "wb") as handle:
                handle.write(text)
            return load_settings(path)

    def test_unusable_files_give_defaults(self):
        for text in (b"[1, 2]", b"\xff\xfe\x00", b"null"):
            with self.subTest(text=text):
                self.assertEqual(self.load(text).fps, 30)

    def test_wrongly_typed_values_are_ignored(self):
        settings = self.load(
            b'{"fps": "fast", "output_height": null, "camera_percent": 30, "camera": "' + Device("x").name.encode() + b'"}'
        )
        self.assertEqual((settings.fps, settings.output_height, settings.camera_percent), (30, 0, 30))


if __name__ == "__main__":
    unittest.main()
