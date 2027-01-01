"""Slow work the window runs off the UI thread. Each function returns ``(kind, payload)``."""

from __future__ import annotations

import os
import tempfile

from .devices import list_av_devices
from .model import RecordingConfig
from .preflight import PreflightError, preflight
from .recorder import Recorder, RecorderError, render_preview
from .settings import device_scan_log_path

PREVIEW_FILE = "cornercam_preview.png"


def scan_devices(ffmpeg: str):
    devices = list_av_devices(ffmpeg)
    try:
        os.makedirs(os.path.dirname(device_scan_log_path()), exist_ok=True)
        with open(device_scan_log_path(), "w", encoding="utf-8") as log:
            log.write(devices.raw_output)
    except OSError:
        pass  # the log is a troubleshooting aid only; the scan result still counts
    return "devices", devices


def start_recording(ffmpeg: str, recorder: Recorder, config: RecordingConfig, folder: str):
    try:
        checked = preflight(ffmpeg, config)
        return "started", recorder.start(checked, folder)
    except PreflightError as error:
        return "device_error", (str(error), error.capability)
    except RecorderError as error:
        return "error", str(error)


def stop_recording(recorder: Recorder):
    try:
        return "saved", recorder.stop()
    except RecorderError as error:
        return "error", str(error)


def salvage_recording(recorder: Recorder):
    """ffmpeg quit on its own: keep what was written and report why."""
    log = recorder.log_text()
    try:
        return "interrupted", (recorder.stop(), log)
    except RecorderError as error:
        return "error", str(error)


def make_preview(ffmpeg: str, config: RecordingConfig):
    path = os.path.join(tempfile.gettempdir(), PREVIEW_FILE)
    try:
        render_preview(ffmpeg, config, path)
    except RecorderError as error:
        return "error", str(error)
    return "preview", path
