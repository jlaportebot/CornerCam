"""End-to-end tests against real Windows devices.

CI installs a virtual webcam (Unity Capture, screen-capture-recorder), a WDM
microphone (VB-CABLE) and a second monitor (Virtual Display Driver) on the runner,
then sets these environment variables. Locally they are skipped.

    CORNERCAM_VIRTUAL_DEVICES=1     the virtual camera/microphone are installed
    CORNERCAM_EXPECT_MONITORS=N     N monitors are attached
    CORNERCAM_EXPECT_DPI_AWARE=1    the ffmpeg under test is the patched, bundled one
"""

import os
import sys
import tempfile
import threading
import time
import unittest

from cornercam.devices import default_screen, list_av_devices, screen_choices
from cornercam.ffmpeg_locator import ffmpeg_dpi_awareness
from cornercam.model import Device, RecordingConfig
from cornercam.preflight import preflight
from cornercam.recorder import Recorder
from cornercam.winutil import monitor_count

from .helpers import duration_seconds, ffmpeg_or_none, pixel_at, probe

FFMPEG = ffmpeg_or_none()
ON_WINDOWS = sys.platform == "win32" and FFMPEG is not None
HAS_VIRTUAL_DEVICES = ON_WINDOWS and os.environ.get("CORNERCAM_VIRTUAL_DEVICES") == "1"
EXPECTED_MONITORS = int(os.environ.get("CORNERCAM_EXPECT_MONITORS", "0")) if ON_WINDOWS else 0
VIRTUAL_CAMERA = "Unity Video Capture"
VIRTUAL_MIC = "CABLE Output (VB-Audio Virtual Cable)"
RECORD_SECONDS = 3
COLOURS = [("#ff0000", (255, 0, 0)), ("#00ff00", (0, 255, 0)), ("#0000ff", (0, 0, 255))]
TOLERANCE = 70
GUI_SCAN_TIMEOUT_SECONDS = 30


def close_to(actual, expected) -> bool:
    return all(abs(a - e) <= TOLERANCE for a, e in zip(actual, expected, strict=True))


def find(devices, name) -> Device:
    return next(device for device in devices if device.name == name)


@unittest.skipUnless(HAS_VIRTUAL_DEVICES, "needs CI virtual camera + microphone")
class DeviceDetectionTests(unittest.TestCase):
    def test_detects_the_cameras_and_microphones_windows_has(self):
        devices = list_av_devices(FFMPEG)
        names = [d.name for d in devices.cameras], [d.name for d in devices.microphones]
        self.assertIn(VIRTUAL_CAMERA, names[0], devices.raw_output)
        self.assertIn("screen-capture-recorder", names[0], devices.raw_output)
        self.assertIn(VIRTUAL_MIC, names[1], devices.raw_output)

    def test_preflight_opens_the_camera_and_the_wdm_microphone(self):
        devices = list_av_devices(FFMPEG)
        config = RecordingConfig(
            area=default_screen(screen_choices((1024, 768))),
            camera=find(devices.cameras, VIRTUAL_CAMERA),
            microphone=find(devices.microphones, VIRTUAL_MIC),
        )
        preflight(FFMPEG, config)

    def test_records_screen_camera_and_microphone_into_one_mp4(self):
        devices = list_av_devices(FFMPEG)
        config = RecordingConfig(
            area=default_screen(screen_choices((1024, 768))),
            camera=find(devices.cameras, VIRTUAL_CAMERA),
            microphone=find(devices.microphones, VIRTUAL_MIC),
            fps=15,
        )
        checked = preflight(FFMPEG, config)
        with tempfile.TemporaryDirectory() as folder:
            recorder = Recorder(FFMPEG)
            recorder.start(checked, folder)
            time.sleep(RECORD_SECONDS)
            report = probe(FFMPEG, recorder.stop())
        self.assertIn("Video: h264", report)
        self.assertIn("Audio: aac", report)
        self.assertGreater(duration_seconds(report), RECORD_SECONDS - 1)

    def test_the_app_window_lists_the_camera_and_microphone(self):
        os.environ["CORNERCAM_FFMPEG"] = FFMPEG
        from cornercam.gui import CornerCamApp

        app = CornerCamApp()
        self.addCleanup(app.destroy)
        deadline = time.monotonic() + GUI_SCAN_TIMEOUT_SECONDS
        while not app.devices.cameras and time.monotonic() < deadline:
            app.update()
            time.sleep(0.05)
        self.assertIn(VIRTUAL_CAMERA, app.camera_box["values"])
        self.assertIn(VIRTUAL_MIC, app.mic_box["values"])
        self.assertNotEqual(app.camera_var.get(), "None")
        self.assertNotEqual(app.mic_var.get(), "None")


@unittest.skipUnless(ON_WINDOWS and os.environ.get("CORNERCAM_EXPECT_DPI_AWARE") == "1", "bundled ffmpeg only")
class FfmpegDpiTests(unittest.TestCase):
    def test_bundled_ffmpeg_is_per_monitor_dpi_aware(self):
        self.assertEqual(ffmpeg_dpi_awareness(FFMPEG), 2)


@unittest.skipUnless(EXPECTED_MONITORS >= 2, "needs CI virtual monitors")
class MultiMonitorTests(unittest.TestCase):
    """Covers each monitor with a different solid colour, records each choice, decodes it."""

    @classmethod
    def setUpClass(cls):
        import ctypes
        import tkinter as tk

        ctypes.windll.user32.SetCursorPos(0, 0)
        cls.choices = screen_choices((1024, 768))
        cls.monitors = [c for c in cls.choices if c.label.startswith("Screen ")]
        cls.root = tk.Tk()
        cls.root.withdraw()
        for monitor, (colour, _rgb) in zip(cls.monitors, COLOURS, strict=False):
            cover = tk.Toplevel(cls.root, bg=colour)
            cover.overrideredirect(True)
            cover.attributes("-topmost", True)
            cover.geometry(f"{monitor.width}x{monitor.height}+{monitor.x}+{monitor.y}")
        cls.pump(1.0)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    @classmethod
    def pump(cls, seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            cls.root.update()
            time.sleep(0.02)

    def record(self, area) -> str:
        """Record in a thread while this thread keeps the colour windows painted."""
        folder = tempfile.mkdtemp()
        result: dict = {}

        def work():
            recorder = Recorder(FFMPEG)
            recorder.start(RecordingConfig(area=area, fps=10), folder)
            time.sleep(2)
            result["path"] = recorder.stop()

        worker = threading.Thread(target=work)
        worker.start()
        while worker.is_alive():
            self.pump(0.1)
        return result["path"]

    def test_every_monitor_is_detected_with_an_all_screens_option(self):
        self.assertEqual(len(self.monitors), EXPECTED_MONITORS)
        self.assertEqual(len(self.monitors), monitor_count())
        self.assertTrue(self.choices[0].label.startswith("All screens"))
        self.assertEqual(sum(1 for m in self.monitors if m.is_primary), 1)

    def test_each_monitor_records_only_that_monitor(self):
        for monitor, (_colour, rgb) in zip(self.monitors, COLOURS, strict=False):
            with self.subTest(screen=monitor.label):
                path = self.record(monitor)
                report = probe(FFMPEG, path)
                self.assertIn(f"{monitor.width}x{monitor.height}", report)
                centre = pixel_at(FFMPEG, path, monitor.width // 2, monitor.height // 2)
                self.assertTrue(close_to(centre, rgb), f"{monitor.label}: centre pixel {centre}, expected {rgb}")

    def test_all_screens_records_every_monitor_in_place(self):
        everything = self.choices[0]
        path = self.record(everything)
        self.assertIn(f"{everything.width}x{everything.height}", probe(FFMPEG, path))
        for monitor, (_colour, rgb) in zip(self.monitors, COLOURS, strict=False):
            x = monitor.x - everything.x + monitor.width // 2
            y = monitor.y - everything.y + monitor.height // 2
            self.assertTrue(close_to(pixel_at(FFMPEG, path, x, y), rgb), monitor.label)


if __name__ == "__main__":
    unittest.main()
