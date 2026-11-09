import unittest

from cornercam.model import AudioFormat, Device, RecordingConfig, ScreenArea
from cornercam.preflight import PreflightError, check_camera, find_microphone_format, preflight
from cornercam.privacy import CAMERA, MICROPHONE

MIC = Device("Microphone Array (Realtek(R) Audio)")
CAM = Device("Integrated Webcam")
OPTIONS_LOG = """[in#0 @ 1]  Pin "Capture" (alternative pin name "Capture")
[in#0 @ 1]   ch= 2, bits=16, rate= 44100
[in#0 @ 1]   ch= 1, bits=16, rate= 44100
[in#0 @ 1]   ch= 2, bits=16, rate= 48000
"""
ALLOW_ALL = lambda _hive, _key: "Allow"  # noqa: E731
DENY_DESKTOP_APPS = lambda _hive, key: "Deny" if key.endswith("NonPackaged") else "Allow"  # noqa: E731


class FakeFfmpeg:
    """Answers device checks according to which audio formats 'work'."""

    def __init__(self, default_works=True, working_rates=(), camera_works=True):
        self.default_works = default_works
        self.working_rates = set(working_rates)
        self.camera_works = camera_works
        self.commands: list[list[str]] = []

    def __call__(self, command):
        self.commands.append(command)
        if "-list_options" in command:
            return 1, OPTIONS_LOG
        if any(part.startswith("video=") for part in command):
            return (0, "") if self.camera_works else (1, "Could not run graph")
        if "-sample_rate" in command:
            rate = int(command[command.index("-sample_rate") + 1])
            return (0, "") if rate in self.working_rates else (1, "Could not set audio only options")
        return (0, "") if self.default_works else (1, "Could not find output pin from audio only capture device.")


class MicrophoneFormatTests(unittest.TestCase):
    def test_default_format_is_used_when_it_works(self):
        fake = FakeFfmpeg(default_works=True)
        self.assertIsNone(find_microphone_format("ffmpeg", MIC, fake, ALLOW_ALL))
        self.assertEqual(len(fake.commands), 1)

    def test_falls_back_to_a_listed_48k_stereo_format(self):
        fake = FakeFfmpeg(default_works=False, working_rates={48000})
        self.assertEqual(find_microphone_format("ffmpeg", MIC, fake, ALLOW_ALL), AudioFormat(2, 16, 48000))

    def test_tries_other_listed_formats_when_the_preferred_one_fails(self):
        fake = FakeFfmpeg(default_works=False, working_rates={44100})
        self.assertEqual(find_microphone_format("ffmpeg", MIC, fake, ALLOW_ALL).rate, 44100)

    def test_nothing_works_raises_with_ffmpeg_log(self):
        fake = FakeFfmpeg(default_works=False)
        with self.assertRaises(PreflightError) as caught:
            find_microphone_format("ffmpeg", MIC, fake, ALLOW_ALL)
        self.assertEqual(caught.exception.capability, MICROPHONE)
        self.assertIn("Could not set audio only options", str(caught.exception))

    def test_blocked_by_privacy_says_exactly_which_switch(self):
        with self.assertRaises(PreflightError) as caught:
            find_microphone_format("ffmpeg", MIC, FakeFfmpeg(default_works=False), DENY_DESKTOP_APPS)
        self.assertIn("Let desktop apps access your microphone", str(caught.exception))


class CameraTests(unittest.TestCase):
    def test_camera_that_opens_passes(self):
        check_camera("ffmpeg", CAM, FakeFfmpeg(), ALLOW_ALL)

    def test_busy_camera_mentions_other_apps(self):
        with self.assertRaises(PreflightError) as caught:
            check_camera("ffmpeg", CAM, FakeFfmpeg(camera_works=False), ALLOW_ALL)
        self.assertEqual(caught.exception.capability, CAMERA)
        self.assertIn("in use by another app", str(caught.exception))

    def test_second_same_named_camera_is_checked_by_number(self):
        fake = FakeFfmpeg()
        check_camera("ffmpeg", Device("USB Camera", 1), fake, ALLOW_ALL)
        self.assertIn("-video_device_number", fake.commands[0])


class PreflightTests(unittest.TestCase):
    def test_fills_in_the_working_microphone_format(self):
        config = RecordingConfig(area=ScreenArea(0, 0, 100, 100), camera=CAM, microphone=MIC)
        checked = preflight("ffmpeg", config, FakeFfmpeg(default_works=False, working_rates={48000}), ALLOW_ALL)
        self.assertEqual(checked.microphone_format, AudioFormat(2, 16, 48000))

    def test_screen_only_runs_no_device_checks(self):
        fake = FakeFfmpeg()
        config = RecordingConfig(area=ScreenArea(0, 0, 100, 100))
        self.assertIs(preflight("ffmpeg", config, fake, ALLOW_ALL), config)
        self.assertEqual(fake.commands, [])


if __name__ == "__main__":
    unittest.main()
