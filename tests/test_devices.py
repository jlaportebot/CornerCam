import unittest

from cornercam.devices import default_screen, describe_screens, parse_dshow_listing
from cornercam.model import ScreenArea

# Captured verbatim from the bundled ffmpeg 9.0.2 on a GitHub windows-latest runner
# with screen-capture-recorder, Unity Capture and VB-CABLE installed.
FFMPEG_9_REAL_OUTPUT = r"""[in#0 @ 0000012ea6599e40] "screen-capture-recorder" (video)
[in#0 @ 0000012ea6599e40]   Alternative name "@device_sw_{860BB310-5D01-11D0-BD3B-00A0C911CE86}\{4EA69364-2C8A-4AE6-A561-56E4B5044439}"
[in#0 @ 0000012ea6599e40] "Unity Video Capture" (video)
[in#0 @ 0000012ea6599e40]   Alternative name "@device_sw_{860BB310-5D01-11D0-BD3B-00A0C911CE86}\{5C2CD55C-92AD-4999-8666-912BD3E70010}"
[in#0 @ 0000012ea6599e40] "CABLE Output (VB-Audio Virtual Cable)" (audio)
[in#0 @ 0000012ea6599e40]   Alternative name "@device_cm_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\wave_{98C22941-3F2B-492D-927C-3C355A18B295}"
[in#0 @ 0000012ea6599e40] "virtual-audio-capturer" (audio)
[in#0 @ 0000012ea6599e40]   Alternative name "@device_sw_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\{8E146464-DB61-4309-AFA1-3578E927E935}"
Error opening input file dummy.
"""

# Same runner, before an audio endpoint existed: the type comes out as "(none)".
FFMPEG_9_NONE_TYPE = r"""[in#0 @ 000001f64075a6c0] "virtual-audio-capturer" (none)
[in#0 @ 000001f64075a6c0]   Alternative name "@device_sw_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\{8E146464-DB61-4309-AFA1-3578E927E935}"
"""

FFMPEG_9_NOTHING = """[in#0 @ 000001f64075a6c0] Could not enumerate video devices (or none found).
[in#0 @ 000001f64075a6c0] Could not enumerate audio only devices (or none found).
Error opening input file dummy.
"""

# ffmpeg 5-6 style (dshow prefix) with a typical laptop: a PnP webcam and a mic array.
FFMPEG_6_LAPTOP = r"""[dshow @ 000001] "Integrated Webcam" (video)
[dshow @ 000001]   Alternative name "@device_pnp_\\?\usb#vid_0c45&pid_6a10&mi_00#{65e8773d-8f56-11d0-a3b9-00a0c9223196}\global"
[dshow @ 000001] "Microphone Array (Realtek(R) Audio)" (audio)
[dshow @ 000001]   Alternative name "@device_cm_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\wave_{1}"
[dshow @ 000001] "Elgato Cam Link" (video, audio)
[dshow @ 000001]   Alternative name "@device_pnp_\\?\usb#vid_0fd9&pid_0066#{65e8773d-8f56-11d0-a3b9-00a0c9223196}\global"
"""

# ffmpeg 4 style: section headers, names without a type suffix.
FFMPEG_4_SECTIONS = """[dshow @ 0000] DirectShow video devices (some may be both video and audio devices)
[dshow @ 0000]  "USB Camera"
[dshow @ 0000]     Alternative name "@device_pnp_x"
[dshow @ 0000] DirectShow audio devices
[dshow @ 0000]  "Line In (High Definition Audio)"
[dshow @ 0000]     Alternative name "@device_cm_x"
"""


def names(devices):
    return [device.name for device in devices]


class ParseDshowTests(unittest.TestCase):
    def test_real_ffmpeg_9_output_finds_every_camera_and_microphone(self):
        result = parse_dshow_listing(FFMPEG_9_REAL_OUTPUT)
        self.assertEqual(names(result.cameras), ["screen-capture-recorder", "Unity Video Capture"])
        self.assertEqual(names(result.microphones), ["CABLE Output (VB-Audio Virtual Cable)", "virtual-audio-capturer"])

    def test_devices_are_opened_by_friendly_name(self):
        # ffmpeg 7.1/9.0 reject the "@device_cm_..." alternative name for audio devices
        # (verified on a Windows runner), so the friendly name is what gets opened.
        mic = parse_dshow_listing(FFMPEG_9_REAL_OUTPUT).microphones[0]
        self.assertEqual((mic.name, mic.number), ("CABLE Output (VB-Audio Virtual Cable)", 0))

    def test_none_type_is_classified_by_directshow_category(self):
        result = parse_dshow_listing(FFMPEG_9_NONE_TYPE)
        self.assertEqual(names(result.microphones), ["virtual-audio-capturer"])
        self.assertEqual(result.cameras, [])

    def test_no_devices_gives_empty_lists_and_keeps_the_raw_output(self):
        result = parse_dshow_listing(FFMPEG_9_NOTHING)
        self.assertEqual((result.cameras, result.microphones), ([], []))
        self.assertIn("Could not enumerate", result.raw_output)

    def test_old_dshow_prefix_laptop_with_mic_names_containing_parentheses(self):
        result = parse_dshow_listing(FFMPEG_6_LAPTOP)
        self.assertEqual(names(result.cameras), ["Integrated Webcam", "Elgato Cam Link"])
        self.assertEqual(names(result.microphones), ["Microphone Array (Realtek(R) Audio)", "Elgato Cam Link"])

    def test_ffmpeg_4_section_headers(self):
        result = parse_dshow_listing(FFMPEG_4_SECTIONS)
        self.assertEqual(names(result.cameras), ["USB Camera"])
        self.assertEqual(names(result.microphones), ["Line In (High Definition Audio)"])

    def test_alternative_names_never_appear_as_devices(self):
        result = parse_dshow_listing(FFMPEG_9_REAL_OUTPUT + FFMPEG_6_LAPTOP)
        self.assertFalse(any(name.startswith("@device") for name in names(result.cameras + result.microphones)))

    def test_two_identical_webcams_get_distinct_labels_and_device_numbers(self):
        twin = r"""[in#0 @ 1] "USB Camera" (video)
[in#0 @ 1]   Alternative name "@device_pnp_\\?\usb#a"
[in#0 @ 1] "USB Camera" (video)
[in#0 @ 1]   Alternative name "@device_pnp_\\?\usb#b"
"""
        cameras = parse_dshow_listing(twin).cameras
        self.assertEqual([c.label for c in cameras], ["USB Camera", "USB Camera (2)"])
        self.assertEqual([c.number for c in cameras], [0, 1])

    def test_device_numbers_count_per_category(self):
        both = '[in#0 @ 1] "Cam Link" (video, audio)\n[in#0 @ 1] "Cam Link" (audio)\n'
        result = parse_dshow_listing(both)
        self.assertEqual([c.number for c in result.cameras], [0])
        self.assertEqual([m.number for m in result.microphones], [0, 1])


class DescribeScreensTests(unittest.TestCase):
    def test_single_monitor_has_no_all_screens_entry(self):
        choices = describe_screens([ScreenArea(0, 0, 2880, 1800)], ScreenArea(0, 0, 2880, 1800))
        self.assertEqual([c.label for c in choices], ["Screen 1 - 2880x1800"])
        self.assertTrue(choices[0].is_primary)

    def test_two_monitors_are_numbered_left_to_right_with_positions(self):
        monitors = [ScreenArea(0, 0, 1920, 1080), ScreenArea(-2560, -200, 2560, 1440)]
        choices = describe_screens(monitors, ScreenArea(-2560, -200, 4480, 1440))
        self.assertEqual(
            [c.label for c in choices],
            ["All screens - 4480x1440", "Screen 1 - 2560x1440 (left of primary)", "Screen 2 - 1920x1080 (primary)"],
        )
        self.assertEqual((choices[1].x, choices[1].y), (-2560, -200))

    def test_screens_above_below_and_right_of_primary(self):
        primary = ScreenArea(0, 0, 1920, 1080)
        monitors = [primary, ScreenArea(1920, 0, 1280, 1024), ScreenArea(0, -1080, 1920, 1080), ScreenArea(0, 1080, 1920, 1080)]
        labels = [c.label for c in describe_screens(monitors, ScreenArea(0, -1080, 3200, 3240))]
        self.assertIn("Screen 1 - 1920x1080 (above primary)", labels)
        self.assertIn("Screen 2 - 1920x1080 (primary)", labels)
        self.assertIn("Screen 3 - 1920x1080 (below primary)", labels)
        self.assertIn("Screen 4 - 1280x1024 (right of primary)", labels)

    def test_default_screen_is_the_primary_monitor(self):
        monitors = [ScreenArea(1920, 0, 1920, 1080), ScreenArea(0, 0, 1920, 1080)]
        choices = describe_screens(monitors, ScreenArea(0, 0, 3840, 1080))
        self.assertEqual(default_screen(choices).label, "Screen 1 - 1920x1080 (primary)")

    def test_no_monitor_information_falls_back_to_the_desktop(self):
        choices = describe_screens([], ScreenArea(0, 0, 1280, 720))
        self.assertEqual(choices[0].width, 1280)


if __name__ == "__main__":
    unittest.main()
