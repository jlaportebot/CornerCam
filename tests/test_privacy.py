import unittest

from cornercam.devices import choose_audio_format, parse_audio_options
from cornercam.model import AudioFormat
from cornercam.privacy import CAMERA, MICROPHONE, blocked_message, is_blocked


def reader(values):
    return lambda hive, key: values.get((hive, key.rsplit("\\", 1)[-1]))


class PrivacyTests(unittest.TestCase):
    def test_unset_switches_are_not_reported_as_blocked(self):
        self.assertFalse(is_blocked(MICROPHONE, reader({})))

    def test_device_wide_deny_is_blocked(self):
        self.assertTrue(is_blocked(CAMERA, reader({("HKLM", "webcam"): "Deny"})))

    def test_desktop_apps_deny_is_blocked(self):
        self.assertTrue(is_blocked(MICROPHONE, reader({("HKCU", "NonPackaged"): "Deny"})))

    def test_all_allowed_is_not_blocked(self):
        values = {("HKLM", "microphone"): "Allow", ("HKCU", "microphone"): "Allow", ("HKCU", "NonPackaged"): "Allow"}
        self.assertFalse(is_blocked(MICROPHONE, reader(values)))

    def test_message_names_the_settings_page(self):
        self.assertIn("Privacy & security > Camera", blocked_message(CAMERA))


class AudioOptionTests(unittest.TestCase):
    # Real `-list_options` output from VB-CABLE on a Windows runner (trimmed).
    REAL = """[in#0 @ 1] DirectShow audio only device options (from audio devices)
[in#0 @ 1]  Pin "Capture" (alternative pin name "Capture")
[in#0 @ 1]   ch= 2, bits=16, rate= 44100
[in#0 @ 1]   ch= 1, bits=16, rate= 44100
[in#0 @ 1]   ch= 2, bits= 8, rate=  8000
[in#0 @ 1]   ch= 2, bits=16, rate= 48000
[in#0 @ 1]   ch= 1, bits=16, rate= 96000
"""

    def test_parses_every_format(self):
        formats = parse_audio_options(self.REAL)
        self.assertIn(AudioFormat(2, 8, 8000), formats)
        self.assertEqual(len(formats), 5)

    def test_prefers_48k_16bit_stereo(self):
        self.assertEqual(choose_audio_format(parse_audio_options(self.REAL)), AudioFormat(2, 16, 48000))

    def test_mono_only_mic_array(self):
        formats = [AudioFormat(1, 16, 48000), AudioFormat(4, 16, 48000)]
        self.assertEqual(choose_audio_format(formats), AudioFormat(1, 16, 48000))

    def test_unusual_formats_pick_16_bit_highest_rate(self):
        formats = [AudioFormat(4, 32, 96000), AudioFormat(4, 16, 32000)]
        self.assertEqual(choose_audio_format(formats), AudioFormat(4, 16, 32000))

    def test_no_formats(self):
        self.assertIsNone(choose_audio_format([]))


if __name__ == "__main__":
    unittest.main()
