import os
import unittest

from cornercam.gui import format_clock
from tests.helpers import ffmpeg_or_none

LAPTOP = r"""[in#0 @ 1] "Integrated Webcam" (video)
[in#0 @ 1]   Alternative name "@device_pnp_\\?\usb#vid_0c45"
[in#0 @ 1] "Microphone Array (Realtek(R) Audio)" (audio)
[in#0 @ 1]   Alternative name "@device_cm_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\wave_{1}"
"""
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
        from cornercam.devices import parse_dshow_listing
        from cornercam.gui import CornerCamApp
        from cornercam.model import Corner

        app = CornerCamApp()
        self.addCleanup(app.destroy)
        app.update()
        app._apply_devices(parse_dshow_listing(LAPTOP))
        self.assertEqual(list(app.camera_box["values"]), ["None", "Integrated Webcam"])
        self.assertEqual(list(app.mic_box["values"]), ["None", "Microphone Array (Realtek(R) Audio)"])
        self.assertEqual(app.camera_var.get(), "Integrated Webcam")
        self.assertEqual(app._current_config().microphone.name, "Microphone Array (Realtek(R) Audio)")
        app.corner_var.set("top-left")
        app.camera_var.set("None")
        config = app._current_config()
        self.assertEqual(config.corner, Corner.TOP_LEFT)
        self.assertIsNone(config.camera)
        self.assertGreater(config.area.width, 0)


if __name__ == "__main__":
    unittest.main()
