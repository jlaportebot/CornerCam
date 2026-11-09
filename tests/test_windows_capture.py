"""Real gdigrab capture on a Windows machine (CI runs this on windows-latest)."""

import sys
import tempfile
import time
import unittest

from cornercam.model import RecordingConfig
from cornercam.recorder import Recorder
from cornercam.winutil import virtual_screen

from .helpers import duration_seconds, ffmpeg_or_none, probe

RECORD_SECONDS = 3


@unittest.skipUnless(sys.platform == "win32" and ffmpeg_or_none(), "Windows + ffmpeg only")
class GdigrabCaptureTests(unittest.TestCase):
    def test_desktop_capture_produces_a_playable_mp4(self):
        ffmpeg = ffmpeg_or_none()
        area = virtual_screen()
        self.assertIsNotNone(area)
        with tempfile.TemporaryDirectory() as folder:
            recorder = Recorder(ffmpeg)
            recorder.start(RecordingConfig(area=area, fps=15), folder)
            time.sleep(RECORD_SECONDS)
            path = recorder.stop()
            report = probe(ffmpeg, path)
        self.assertTrue(path.endswith(".mp4"))
        self.assertIn("Video: h264", report)
        self.assertGreater(duration_seconds(report), 1.5)


if __name__ == "__main__":
    unittest.main()
