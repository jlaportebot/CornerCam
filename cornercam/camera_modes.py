"""Picks a camera mode that delivers the recording's frame rate.

Opened without options, many webcams start in their driver's default mode: a large
uncompressed size at 5-10 fps, or far more pixels than the small corner overlay needs.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from .model import Device, VideoMode

MAX_USEFUL_WIDTH = 1280
FPS_TOLERANCE = 0.5
# "  vcodec=mjpeg  min s=1280x720 fps=30 max s=1280x720 fps=30"
_MODE = re.compile(
    r"(?P<kind>vcodec|pixel_format)=(?P<value>\S+)\s+min s=\d+x\d+ fps=(?P<min_fps>[\d.]+)\s+"
    r"max s=(?P<width>\d+)x(?P<height>\d+) fps=(?P<max_fps>[\d.]+)"
)

# (command) -> (exit code, ffmpeg log)
Runner = Callable[[list[str]], "tuple[int, str]"]


def _requested_fps(match: re.Match, target_fps: int) -> str:
    """The target rate when the range allows it, else the driver's own exact text."""
    if float(match["min_fps"]) > target_fps:
        return match["min_fps"]
    return f"{target_fps}" if float(match["max_fps"]) >= target_fps else match["max_fps"]


def parse_dshow_modes(text: str, target_fps: int) -> list[VideoMode]:
    modes = []
    for match in _MODE.finditer(text):
        is_codec = match["kind"] == "vcodec"
        modes.append(
            VideoMode(
                int(match["width"]),
                int(match["height"]),
                _requested_fps(match, target_fps),
                codec=match["value"] if is_codec else "",
                pixel_format="" if is_codec else match["value"],
            )
        )
    return modes


def choose_camera_mode(modes: list[VideoMode], target_fps: int, needed_width: int) -> VideoMode | None:
    """The smallest mode covering the overlay at full rate (else the widest), raw preferred."""
    fast = [mode for mode in modes if float(mode.fps) >= target_fps - FPS_TOLERANCE]
    wanted = min(needed_width, MAX_USEFUL_WIDTH)

    def rank(mode: VideoMode) -> tuple:
        narrow = mode.width < wanted
        size = mode.width * mode.height
        return narrow, mode.width > MAX_USEFUL_WIDTH, -size if narrow else size, bool(mode.codec)

    return min(fast, key=rank, default=None)


def list_modes_command(ffmpeg: str, camera: Device) -> list[str]:
    number = ["-video_device_number", str(camera.number)] if camera.number else []
    return [ffmpeg, "-hide_banner", "-list_options", "true", "-f", "dshow", *number, "-i", f"video={camera.name}"]


def find_camera_mode(ffmpeg: str, camera: Device, target_fps: int, needed_width: int, run: Runner) -> VideoMode | None:
    """None when the modes cannot be listed; the camera then opens with its default."""
    _code, log = run(list_modes_command(ffmpeg, camera))  # listing always "fails": there is no output
    return choose_camera_mode(parse_dshow_modes(log, target_fps), target_fps, needed_width)
