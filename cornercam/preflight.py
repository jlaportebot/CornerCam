"""Opens the chosen camera and microphone briefly before recording starts.

A device that is listed is not always openable: another app may hold the camera,
Windows privacy settings may block it, or a microphone driver may refuse ffmpeg's
default format. Checking first turns those into clear messages, and lets us fall
back to an explicit audio format the driver says it supports.
"""

from __future__ import annotations

import dataclasses
import subprocess
from collections.abc import Callable

from .camera_modes import find_camera_mode
from .devices import choose_audio_format, parse_audio_options
from .ffmpeg_cmd import audio_format_args, camera_mode_args, camera_width, device_number_args
from .model import AudioFormat, Device, RecordingConfig, VideoMode
from .privacy import CAMERA, MICROPHONE, blocked_message, is_blocked
from .winutil import CREATE_NO_WINDOW

CHECK_TIMEOUT_SECONDS = 20
LOG_TAIL_CHARS = 700
MIC_TEST_SECONDS = "0.5"

# (command) -> (exit code, ffmpeg log)
Runner = Callable[[list[str]], "tuple[int, str]"]


class PreflightError(RuntimeError):
    def __init__(self, message: str, capability: str) -> None:
        super().__init__(message)
        self.capability = capability


def run_ffmpeg(command: list[str]) -> tuple[int, str]:
    try:
        run = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=CHECK_TIMEOUT_SECONDS,
            creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return 1, "timed out opening the device"
    except OSError as error:
        return 1, f"could not run ffmpeg: {error}"
    return run.returncode, run.stderr


def camera_check_command(ffmpeg: str, camera: Device, mode: VideoMode | None = None) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "dshow", *camera_mode_args(mode),
        *device_number_args("video", camera),
        "-i", f"video={camera.name}", "-frames:v", "1", "-f", "null", "-",
    ]  # fmt: skip


def microphone_check_command(ffmpeg: str, microphone: Device, audio_format: AudioFormat | None) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "dshow", *audio_format_args(audio_format),
        *device_number_args("audio", microphone), "-i", f"audio={microphone.name}",
        "-t", MIC_TEST_SECONDS, "-f", "null", "-",
    ]  # fmt: skip


def microphone_options_command(ffmpeg: str, microphone: Device) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-list_options", "true", "-f", "dshow",
        *device_number_args("audio", microphone), "-i", f"audio={microphone.name}",
    ]  # fmt: skip


def _failure(capability: str, device: Device, log: str, read_value=None) -> PreflightError:
    if is_blocked(capability, read_value):
        return PreflightError(blocked_message(capability), capability)
    kind = "camera" if capability == CAMERA else "microphone"
    hint = (
        "It may be in use by another app (Teams, Zoom, the Camera app); close that app and try again."
        if capability == CAMERA
        else "Check that it is plugged in and enabled in Windows Sound settings."
    )
    detail = log.strip()[-LOG_TAIL_CHARS:]
    return PreflightError(f"Could not open the {kind} '{device.display_name}'. {hint}\n\nffmpeg said:\n{detail}", capability)


def check_camera(ffmpeg: str, camera: Device, run: Runner = run_ffmpeg, read_value=None) -> None:
    code, log = run(camera_check_command(ffmpeg, camera))
    if code != 0:
        raise _failure(CAMERA, camera, log, read_value)


def usable_camera_mode(ffmpeg: str, config: RecordingConfig, run: Runner = run_ffmpeg) -> VideoMode | None:
    """A full-rate mode the camera really opens in, or None to leave it at its default."""
    mode = find_camera_mode(ffmpeg, config.camera, config.fps, camera_width(config), run)
    if mode is None or run(camera_check_command(ffmpeg, config.camera, mode))[0] != 0:
        return None
    return mode


def find_microphone_format(ffmpeg: str, microphone: Device, run: Runner = run_ffmpeg, read_value=None) -> AudioFormat | None:
    """Return None if the driver's default format works, else a format that does."""
    code, log = run(microphone_check_command(ffmpeg, microphone, None))
    if code == 0:
        return None
    _code, options_log = run(microphone_options_command(ffmpeg, microphone))
    formats = parse_audio_options(options_log)
    preferred = choose_audio_format(formats)
    for audio_format in [preferred, *formats] if preferred else formats:
        code, log = run(microphone_check_command(ffmpeg, microphone, audio_format))
        if code == 0:
            return audio_format
    raise _failure(MICROPHONE, microphone, log, read_value)


def preflight(ffmpeg: str, config: RecordingConfig, run: Runner = run_ffmpeg, read_value=None) -> RecordingConfig:
    """Verify the devices open; return the config with a working microphone format."""
    if config.camera is not None:
        check_camera(ffmpeg, config.camera, run, read_value)
        config = dataclasses.replace(config, camera_mode=usable_camera_mode(ffmpeg, config, run))
    if config.microphone is None:
        return config
    audio_format = find_microphone_format(ffmpeg, config.microphone, run, read_value)
    return dataclasses.replace(config, microphone_format=audio_format)
