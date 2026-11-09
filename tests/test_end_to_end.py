"""Real ffmpeg, synthetic sources: records, stops, remuxes and inspects the MP4."""

import os
import tempfile
import time
import unittest

from cornercam.model import Corner, Device, RecordingConfig
from cornercam.recorder import Recorder, RecorderError, render_preview

from .helpers import SCREEN, LavfiBackend, duration_seconds, ffmpeg_or_none, pixel_at, probe

FFMPEG = ffmpeg_or_none()
RECORD_SECONDS = 3
RED_MIN, OTHER_MAX = 150, 100


def is_red(rgb) -> bool:
    return rgb[0] > RED_MIN and rgb[1] < OTHER_MAX and rgb[2] < OTHER_MAX


def is_blue(rgb) -> bool:
    return rgb[2] > RED_MIN and rgb[0] < OTHER_MAX and rgb[1] < OTHER_MAX


@unittest.skipIf(FFMPEG is None, "no ffmpeg available")
class RecordingEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def record(self, **overrides) -> str:
        values = {"area": SCREEN, "camera": Device("red"), "microphone": Device("tone"), "fps": 15}
        values.update(overrides)
        recorder = Recorder(FFMPEG, LavfiBackend())
        recorder.start(RecordingConfig(**values), self.dir.name)
        self.assertTrue(recorder.is_recording)
        time.sleep(RECORD_SECONDS)
        return recorder.stop()

    def test_produces_an_mp4_with_h264_video_and_aac_audio(self):
        path = self.record()
        report = probe(FFMPEG, path)
        self.assertTrue(path.endswith(".mp4"))
        self.assertIn("Video: h264", report)
        self.assertIn("Audio: aac", report)
        self.assertIn("640x360", report)
        self.assertGreater(duration_seconds(report), RECORD_SECONDS - 1.5)

    def test_intermediate_mkv_is_removed_after_remux(self):
        path = self.record()
        self.assertEqual(sorted(os.listdir(self.dir.name)), [os.path.basename(path)])

    def test_camera_lands_in_the_chosen_corner_only(self):
        centres = {
            Corner.TOP_LEFT: (24 + 70, 24 + 52),
            Corner.TOP_RIGHT: (640 - 24 - 70, 24 + 52),
            Corner.BOTTOM_LEFT: (24 + 70, 360 - 24 - 52),
            Corner.BOTTOM_RIGHT: (640 - 24 - 70, 360 - 24 - 52),
        }
        for corner, expected in centres.items():
            with self.subTest(corner=corner.value):
                path = self.record(corner=corner)
                self.assertTrue(is_red(pixel_at(FFMPEG, path, *expected)))
                for other, point in centres.items():
                    if other is not corner:
                        self.assertTrue(is_blue(pixel_at(FFMPEG, path, *point)))
                os.remove(path)

    def test_screen_only_has_no_audio_stream(self):
        report = probe(FFMPEG, self.record(camera=None, microphone=None))
        self.assertNotIn("Audio:", report)
        self.assertIn("Video: h264", report)

    def test_output_height_scales_the_video(self):
        report = probe(FFMPEG, self.record(output_height=180))
        self.assertIn("320x180", report)

    def test_preview_writes_a_png(self):
        png = os.path.join(self.dir.name, "p.png")
        render_preview(FFMPEG, RecordingConfig(area=SCREEN, camera=Device("red")), png, LavfiBackend())
        self.assertGreater(os.path.getsize(png), 0)

    def test_second_start_while_recording_is_rejected(self):
        recorder = Recorder(FFMPEG, LavfiBackend())
        recorder.start(RecordingConfig(area=SCREEN, fps=15), self.dir.name)
        self.addCleanup(recorder.stop)
        with self.assertRaises(RecorderError):
            recorder.start(RecordingConfig(area=SCREEN, fps=15), self.dir.name)

    def test_stop_without_start_raises(self):
        with self.assertRaises(RecorderError):
            Recorder(FFMPEG).stop()

    def test_bad_ffmpeg_arguments_fail_fast_with_the_log(self):
        class Broken(LavfiBackend):
            def screen_args(self, config):
                return ["-f", "lavfi", "-i", "nonexistent_source_xyz"]

        recorder = Recorder(FFMPEG, Broken())
        with self.assertRaises(RecorderError) as caught:
            recorder.start(RecordingConfig(area=SCREEN), self.dir.name)
        self.assertFalse(recorder.is_recording)
        self.assertIn("ffmpeg stopped immediately", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
