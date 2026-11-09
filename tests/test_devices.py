import unittest

from cornercam.devices import parse_dshow_listing

NEW_FORMAT = """
[dshow @ 000001] "Integrated Webcam" (video)
[dshow @ 000001]   Alternative name "@device_pnp_\\\\?\\usb#vid_04f2"
[dshow @ 000001] "OBS Virtual Camera" (video)
[dshow @ 000001] "Microphone (Realtek(R) Audio)" (audio)
[dshow @ 000001]   Alternative name "@device_cm_{33D9A762}\\wave_{1}"
[dshow @ 000001] "Headset (WH-1000XM4)" (audio)
dummy: Immediate exit requested
"""

OLD_FORMAT = """
[dshow @ 0000] DirectShow video devices (some may be both video and audio devices)
[dshow @ 0000]  "USB Camera"
[dshow @ 0000]     Alternative name "@device_pnp_x"
[dshow @ 0000] DirectShow audio devices
[dshow @ 0000]  "Line In (High Definition Audio)"
[dshow @ 0000]     Alternative name "@device_cm_x"
"""


class ParseDshowTests(unittest.TestCase):
    def test_new_format_splits_cameras_and_microphones(self):
        result = parse_dshow_listing(NEW_FORMAT)
        self.assertEqual(result.cameras, ["Integrated Webcam", "OBS Virtual Camera"])
        self.assertEqual(result.microphones, ["Microphone (Realtek(R) Audio)", "Headset (WH-1000XM4)"])

    def test_old_format_uses_section_headers(self):
        result = parse_dshow_listing(OLD_FORMAT)
        self.assertEqual(result.cameras, ["USB Camera"])
        self.assertEqual(result.microphones, ["Line In (High Definition Audio)"])

    def test_alternative_names_are_ignored(self):
        result = parse_dshow_listing(NEW_FORMAT)
        self.assertFalse(any("@device" in name for name in result.cameras + result.microphones))

    def test_garbage_gives_empty_lists(self):
        result = parse_dshow_listing("Could not enumerate devices\n")
        self.assertEqual((result.cameras, result.microphones), ([], []))

    def test_duplicate_names_are_listed_once(self):
        result = parse_dshow_listing(NEW_FORMAT + '[dshow @ 1] "Integrated Webcam" (video)\n')
        self.assertEqual(result.cameras.count("Integrated Webcam"), 1)


if __name__ == "__main__":
    unittest.main()
