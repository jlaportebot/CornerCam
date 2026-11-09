"""Finds cameras, microphones and monitors."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

from .model import ScreenArea
from .winutil import CREATE_NO_WINDOW, list_monitors, virtual_screen

LIST_TIMEOUT_SECONDS = 15
_NEW_STYLE = re.compile(r'^\[dshow[^\]]*\]\s+"(?P<name>.+)"\s+\((?P<kind>video|audio|none)\)\s*$')
_OLD_STYLE = re.compile(r'^\[dshow[^\]]*\]\s+"(?P<name>.+)"\s*$')
_SECTION = re.compile(r"DirectShow (?P<kind>video|audio) devices")


@dataclass
class DeviceLists:
    cameras: list[str] = field(default_factory=list)
    microphones: list[str] = field(default_factory=list)


def parse_dshow_listing(text: str) -> DeviceLists:
    """Parse `ffmpeg -list_devices true -f dshow -i dummy` output (old and new formats)."""
    result = DeviceLists()
    section = None
    for line in text.splitlines():
        found = _SECTION.search(line)
        if found:
            section = found.group("kind")
            continue
        if "Alternative name" in line:
            continue
        _add_device(result, line, section)
    return result


def _add_device(result: DeviceLists, line: str, section: str | None) -> None:
    new = _NEW_STYLE.match(line)
    if new:
        kind, name = new.group("kind"), new.group("name")
    else:
        old = _OLD_STYLE.match(line)
        if not old or section is None:
            return
        kind, name = section, old.group("name")
    target = {"video": result.cameras, "audio": result.microphones}.get(kind)
    if target is not None and name not in target:
        target.append(name)


def list_av_devices(ffmpeg: str) -> DeviceLists:
    command = [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
    try:
        run = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=LIST_TIMEOUT_SECONDS, creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return DeviceLists()
    return parse_dshow_listing(run.stderr)


def screen_choices(fallback_size: tuple[int, int]) -> list[ScreenArea]:
    """All screens first, then each monitor on its own."""
    monitors = list_monitors()
    desktop = virtual_screen()
    if desktop is None:
        width, height = fallback_size
        return [ScreenArea(0, 0, width, height, "Main screen")]
    choices = [desktop]
    if len(monitors) > 1:
        choices += monitors
    return choices
