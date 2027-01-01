"""Screen queue, camera mode choice and device clock alignment."""

import unittest

from cornercam.camera_modes import choose_camera_mode, find_camera_mode, parse_dshow_modes
from cornercam.ffmpeg_cmd import build_preview_command, build_record_command, screen_queue_size
from cornercam.model import Device, RecordingConfig, ScreenArea, VideoMode
from cornercam.preflight import preflight

CAM = Device("Integrated Webcam")
LISTING = """[in#0 @ 1]   pixel_format=yuyv422  min s=1920x1080 fps=5 max s=1920x1080 fps=5
[in#0 @ 1]   vcodec=mjpeg  min s=1920x1080 fps=30 max s=1920x1080 fps=30
[in#0 @ 1]   vcodec=mjpeg  min s=1280x720 fps=15 max s=1280x720 fps=60.0002
[in#0 @ 1]   vcodec=mjpeg  min s=640x360 fps=30 max s=640x360 fps=30
[in#0 @ 1]   pixel_format=yuyv422  min s=640x360 fps=30 max s=640x360 fps=30
[in#0 @ 1]   pixel_format=yuyv422  min s=160x120 fps=30 max s=160x120 fps=30
"""


def config(**overrides) -> RecordingConfig:
    values = {"area": ScreenArea(0, 0, 1920, 1080), "camera": CAM, "microphone": Device("Mic")}
    values.update(overrides)
    return RecordingConfig(**values)


def value_after(command, option):
    return command[command.index(option) + 1]


class ScreenQueueTests(unittest.TestCase):
    def test_holds_about_a_second_of_frames(self):
        self.assertEqual(screen_queue_size(config()), 30)

    def test_memory_cap_limits_large_screens(self):
        self.assertLess(screen_queue_size(config(area=ScreenArea(0, 0, 7680, 2160), fps=60)), 60)
        self.assertEqual(screen_queue_size(config(area=ScreenArea(0, 0, 30000, 30000))), 8)

    def test_screen_input_gets_the_queue(self):
        command = build_record_command("ffmpeg", config(), "o.mkv")
        first_input = command.index("-i")
        self.assertEqual(value_after(command[:first_input], "-thread_queue_size"), "30")


class CameraModeTests(unittest.TestCase):
    def test_picks_the_smallest_mode_wide_enough_at_the_recording_rate(self):
        mode = choose_camera_mode(parse_dshow_modes(LISTING, 30), 30, 460)
        self.assertEqual(mode, VideoMode(640, 360, "30", pixel_format="yuyv422"))

    def test_slow_modes_are_never_chosen(self):
        slow = [VideoMode(1920, 1080, "5", pixel_format="yuyv422")]
        self.assertIsNone(choose_camera_mode(slow, 30, 460))

    def test_rate_inside_a_range_is_requested_exactly(self):
        mode = choose_camera_mode(parse_dshow_modes(LISTING, 30), 30, 1000)
        self.assertEqual((mode.width, mode.fps), (1280, "30"))

    def test_failed_listing_gives_no_mode(self):
        self.assertIsNone(find_camera_mode("ffmpeg", CAM, 30, 460, lambda _c: (1, "Could not enumerate")))

    def test_preflight_uses_the_mode_only_if_the_camera_opens_with_it(self):
        def accepts(command):
            return (1, LISTING) if "-list_options" in command else (0, "")

        def refuses_mode(command):
            if "-list_options" in command:
                return 1, LISTING
            return (1, "Could not set video options") if "-video_size" in command else (0, "")

        self.assertEqual(preflight("ffmpeg", config(microphone=None), accepts).camera_mode.width, 640)
        self.assertIsNone(preflight("ffmpeg", config(microphone=None), refuses_mode).camera_mode)

    def test_mode_is_passed_before_the_camera_input(self):
        command = build_record_command("ffmpeg", config(camera_mode=VideoMode(640, 360, "30", codec="mjpeg")), "o.mkv")
        camera = command[: command.index(f"video={CAM.name}")]
        self.assertEqual(value_after(camera, "-vcodec"), "mjpeg")
        self.assertIn("640x360", camera)


class ClockAlignmentTests(unittest.TestCase):
    def test_camera_and_microphone_are_synced_to_the_screen(self):
        command = build_record_command("ffmpeg", config(), "o.mkv", sync=True)
        self.assertEqual(command.count("-isync"), 2)
        self.assertEqual(value_after(command, "-isync"), "0")

    def test_no_sync_for_old_ffmpeg_or_for_a_single_frame_preview(self):
        self.assertNotIn("-isync", build_record_command("ffmpeg", config(), "o.mkv"))
        self.assertNotIn("-isync", build_preview_command("ffmpeg", config(), "p.png"))


if __name__ == "__main__":
    unittest.main()
