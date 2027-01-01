"""Locates the ffmpeg binary: bundled with the app first, then PATH."""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys

from .winutil import CREATE_NO_WINDOW, process_dpi_awareness

BUNDLED_NAME = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
VERSION_TIMEOUT_SECONDS = 15
DPI_QUERY_DELAY_SECONDS = 1.0


class FfmpegNotFoundError(RuntimeError):
    pass


def find_ffmpeg() -> str:
    override = os.environ.get("CORNERCAM_FFMPEG")
    if override and os.path.isfile(override):
        return override
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        candidate = os.path.join(bundle_dir, BUNDLED_NAME)
        if os.path.isfile(candidate):
            return candidate
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path
    raise FfmpegNotFoundError("ffmpeg was not found: it is not bundled and not on PATH")


@functools.lru_cache(maxsize=4)
def supports_isync(ffmpeg: str) -> bool:
    """False for builds older than 5.1 and when ffmpeg cannot be asked."""
    try:
        run = subprocess.run(
            [ffmpeg, "-hide_banner", "-h", "full"], capture_output=True, text=True, errors="replace",
            timeout=VERSION_TIMEOUT_SECONDS, creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "-isync" in run.stdout


def capture_features(ffmpeg: str) -> dict[str, bool]:
    """Report which of the capture/encode features the binary supports."""
    wanted = {"gdigrab": "-devices", "dshow": "-devices", "libx264": "-encoders"}
    outputs: dict[str, str] = {}
    for flag in set(wanted.values()):
        run = subprocess.run(
            [ffmpeg, "-hide_banner", flag], capture_output=True, text=True,
            timeout=VERSION_TIMEOUT_SECONDS, creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
        outputs[flag] = run.stdout
    return {name: name in outputs[flag] for name, flag in wanted.items()}


def ffmpeg_dpi_awareness(ffmpeg: str) -> int | None:
    """DPI awareness of a running ffmpeg (2 = per-monitor; the bundled build is patched)."""
    import time

    command = [ffmpeg, "-hide_banner", "-loglevel", "quiet", "-f", "lavfi", "-i", "nullsrc", "-f", "null", "-"]
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW
    )
    try:
        time.sleep(DPI_QUERY_DELAY_SECONDS)
        return process_dpi_awareness(process.pid)
    finally:
        process.kill()
        process.wait()
