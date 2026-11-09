"""`--self-test`: exercises detection and a short real recording without the GUI.

Used by CI against the frozen .exe, and handy for users: the JSON report says what
was found and why a device could not be used.
"""

from __future__ import annotations

import dataclasses
import json
import os
import time

from .devices import default_screen, list_av_devices, screen_choices
from .ffmpeg_locator import capture_features, ffmpeg_dpi_awareness, find_ffmpeg
from .model import RecordingConfig
from .preflight import PreflightError, preflight
from .recorder import Recorder, RecorderError
from .winutil import monitor_count, set_dpi_aware

SELF_TEST_SECONDS = 3
FALLBACK_SIZE = (1280, 720)


def _record(ffmpeg: str, config: RecordingConfig, folder: str, report: dict) -> bool:
    try:
        checked = preflight(ffmpeg, config)
        report["microphone_format"] = dataclasses.asdict(checked.microphone_format) if checked.microphone_format else None
        recorder = Recorder(ffmpeg)
        recorder.start(checked, folder)
        time.sleep(SELF_TEST_SECONDS)
        report["recording"] = recorder.stop()
        return True
    except (PreflightError, RecorderError) as error:
        report["error"] = str(error)
        return False


def run_self_test(report_path: str) -> int:
    set_dpi_aware()
    ffmpeg = find_ffmpeg()
    devices = list_av_devices(ffmpeg)
    screens = screen_choices(FALLBACK_SIZE)
    report: dict = {
        "ffmpeg": ffmpeg,
        "features": capture_features(ffmpeg),
        "ffmpeg_dpi_awareness": ffmpeg_dpi_awareness(ffmpeg),
        "windows_monitor_count": monitor_count(),
        "screens": [dataclasses.asdict(screen) for screen in screens],
        "cameras": [dataclasses.asdict(camera) for camera in devices.cameras],
        "microphones": [dataclasses.asdict(mic) for mic in devices.microphones],
        "raw_device_listing": devices.raw_output,
    }
    config = RecordingConfig(
        area=default_screen(screens),
        camera=devices.cameras[0] if devices.cameras else None,
        microphone=devices.microphones[0] if devices.microphones else None,
    )
    folder = os.path.dirname(os.path.abspath(report_path))
    ok = _record(ffmpeg, config, folder, report)
    with open(report_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    return 0 if ok else 1
