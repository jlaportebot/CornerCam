import os
import unittest

from cornercam.gui import format_clock
from tests.helpers import ffmpeg_or_none

HAS_DISPLAY = bool(os.environ.get("DISPLAY")) or os.name == "nt"


class ClockTests(unittest.TestCase):
    def test_format_clock(self):
        self.assertEqual(format_clock(0), "00:00:00")
        self.assertEqual(format_clock(3725.9), "01:02:05")


@unittest.skipUnless(HAS_DISPLAY and ffmpeg_or_none(), "needs a display and ffmpeg")
class WindowTests(unittest.TestCase):
    def setUp(self):
        os.environ["CORNERCAM_FFMPEG"] = ffmpeg_or_none()
        self.addCleanup(os.environ.pop, "CORNERCAM_FFMPEG", None)

    def test_window_builds_and_current_config_reflects_choices(self):
        from cornercam.gui import CornerCamApp
        from cornercam.model import Corner

        app = CornerCamApp()
        self.addCleanup(app.destroy)
        app.update()
        app.corner_var.set("top-left")
        app.camera_var.set("None")
        config = app._current_config()
        self.assertEqual(config.corner, Corner.TOP_LEFT)
        self.assertIsNone(config.camera)
        self.assertGreater(config.area.width, 0)


if __name__ == "__main__":
    unittest.main()
