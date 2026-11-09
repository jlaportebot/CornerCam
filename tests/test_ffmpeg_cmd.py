import unittest

from cornercam.ffmpeg_cmd import (
    build_preview_command,
    build_record_command,
    camera_width,
    even,
    output_size,
    overlay_position,
)
from cornercam.model import AudioFormat, Corner, Device, RecordingConfig, ScreenArea

AREA = ScreenArea(-1920, 0, 3840, 1080, "All screens")


def make_config(**overrides) -> RecordingConfig:
    values = {"area": AREA, "camera": Device("Logitech C920"), "microphone": Device("Headset Mic")}
    values.update(overrides)
    return RecordingConfig(**values)


class OverlayPositionTests(unittest.TestCase):
    def test_each_corner_anchors_to_the_right_edges(self):
        self.assertEqual(overlay_position(Corner.TOP_LEFT, 20), "x=20:y=20")
        self.assertEqual(overlay_position(Corner.TOP_RIGHT, 20), "x=main_w-overlay_w-20:y=20")
        self.assertEqual(overlay_position(Corner.BOTTOM_LEFT, 20), "x=20:y=main_h-overlay_h-20")
        self.assertEqual(overlay_position(Corner.BOTTOM_RIGHT, 20), "x=main_w-overlay_w-20:y=main_h-overlay_h-20")


class SizeTests(unittest.TestCase):
    def test_even_never_returns_odd_or_zero(self):
        self.assertEqual(even(101), 100)
        self.assertEqual(even(0), 2)

    def test_output_size_keeps_original_when_height_is_zero(self):
        self.assertEqual(output_size(make_config()), (3840, 1080))

    def test_output_size_scales_down_preserving_aspect(self):
        self.assertEqual(output_size(make_config(output_height=540)), (1920, 540))

    def test_output_size_never_scales_up(self):
        self.assertEqual(output_size(make_config(output_height=2160)), (3840, 1080))

    def test_camera_width_is_clamped_and_even(self):
        self.assertEqual(camera_width(make_config(camera_percent=1)), even(3840 * 0.08))
        self.assertEqual(camera_width(make_config(camera_percent=99)), even(3840 * 0.45))
        self.assertEqual(camera_width(make_config(camera_percent=25)) % 2, 0)


class RecordCommandTests(unittest.TestCase):
    def build(self, **overrides) -> list[str]:
        return build_record_command("ffmpeg", make_config(**overrides), "out.mkv")

    def test_full_command_uses_gdigrab_and_two_dshow_inputs(self):
        command = self.build()
        self.assertIn("gdigrab", command)
        self.assertIn("video=Logitech C920", command)
        self.assertIn("audio=Headset Mic", command)
        self.assertEqual(command[-1], "out.mkv")

    def test_second_identically_named_device_is_picked_by_number(self):
        command = self.build(camera=Device("USB Camera", 1), microphone=Device("USB Audio", 2))
        self.assertEqual(command[command.index("-video_device_number") + 1], "1")
        self.assertEqual(command[command.index("-audio_device_number") + 1], "2")

    def test_first_device_needs_no_number(self):
        command = self.build()
        self.assertNotIn("-video_device_number", command)
        self.assertNotIn("-audio_device_number", command)

    def test_explicit_microphone_format_goes_before_the_audio_input(self):
        command = self.build(microphone_format=AudioFormat(2, 16, 48000))
        rate = command.index("-sample_rate")
        self.assertEqual(command[rate + 1], "48000")
        self.assertEqual(command[command.index("-channels") + 1], "2")
        self.assertLess(rate, command.index("audio=Headset Mic"))

    def test_default_microphone_format_adds_no_options(self):
        self.assertNotIn("-sample_rate", self.build())

    def test_screen_geometry_is_passed_to_gdigrab(self):
        command = self.build()
        self.assertEqual(command[command.index("-offset_x") + 1], "-1920")
        self.assertEqual(command[command.index("-video_size") + 1], "3840x1080")

    def test_audio_is_mapped_from_the_third_input(self):
        command = self.build()
        self.assertEqual(command[command.index("2:a") - 1], "-map")

    def test_without_camera_there_is_no_overlay_and_audio_is_input_one(self):
        command = self.build(camera=None)
        graph = command[command.index("-filter_complex") + 1]
        self.assertNotIn("overlay", graph)
        self.assertIn("1:a", command)

    def test_without_microphone_audio_is_disabled(self):
        command = self.build(microphone=None)
        self.assertIn("-an", command)
        self.assertNotIn("-c:a", command)

    def test_mirror_adds_hflip_only_when_enabled(self):
        graph = lambda c: c[c.index("-filter_complex") + 1]  # noqa: E731
        self.assertIn("hflip", graph(self.build(mirror_camera=True)))
        self.assertNotIn("hflip", graph(self.build(mirror_camera=False)))

    def test_encoder_settings_are_browser_compatible(self):
        command = self.build()
        self.assertEqual(command[command.index("-pix_fmt") + 1], "yuv420p")
        self.assertEqual(command[command.index("-c:v") + 1], "libx264")


class PreviewCommandTests(unittest.TestCase):
    def test_preview_renders_one_frame_with_no_audio(self):
        command = build_preview_command("ffmpeg", make_config(), "p.png")
        self.assertIn("-frames:v", command)
        self.assertFalse(any(part.startswith("audio=") for part in command))
        self.assertEqual(command[-1], "p.png")


if __name__ == "__main__":
    unittest.main()
