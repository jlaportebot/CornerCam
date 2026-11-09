"""Shared test fixtures: a synthetic input backend and ffmpeg helpers."""

from __future__ import annotations

import re
import subprocess

from cornercam.ffmpeg_locator import FfmpegNotFoundError, find_ffmpeg
from cornercam.model import AudioFormat, Device, RecordingConfig, ScreenArea

SCREEN = ScreenArea(0, 0, 640, 360, "Test screen")


class LavfiBackend:
    """Stands in for gdigrab/dshow: solid-colour video and a sine tone, in real time.

    The "device name" is the colour, so a red camera over a blue screen makes the
    overlay position checkable from the decoded pixels.
    """

    def screen_args(self, config: RecordingConfig) -> list[str]:
        size = f"{config.area.width}x{config.area.height}"
        return ["-re", "-f", "lavfi", "-i", f"color=c=blue:size={size}:rate={config.fps}"]

    def camera_args(self, device: Device, config: RecordingConfig) -> list[str]:
        return ["-re", "-f", "lavfi", "-i", f"color=c={device.name}:size=320x240:rate={config.fps}"]

    def microphone_args(self, device: Device, audio_format: AudioFormat | None) -> list[str]:
        rate = audio_format.rate if audio_format else 44100
        return ["-re", "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={rate}"]


def ffmpeg_or_none() -> str | None:
    try:
        return find_ffmpeg()
    except FfmpegNotFoundError:
        pass
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return None


def probe(ffmpeg: str, path: str) -> str:
    """`ffmpeg -i` always exits non-zero without an output; its stderr is the report."""
    return subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True, check=False).stderr


def duration_seconds(report: str) -> float:
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", report)
    if not match:
        return 0.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def pixel_at(ffmpeg: str, path: str, x: int, y: int, at_seconds: float = 1.0) -> tuple[int, int, int]:
    command = [ffmpeg, "-v", "error", "-ss", str(at_seconds), "-i", path, "-frames:v", "1", "-vf", "format=rgb24", "-f", "rawvideo", "-"]
    data = subprocess.run(command, capture_output=True, check=True).stdout
    width = int(re.search(r"[ ,](\d+)x\d+[ ,\[]", probe(ffmpeg, path).split("Video:")[1]).group(1))
    offset = (y * width + x) * 3
    return data[offset], data[offset + 1], data[offset + 2]
