"""Finds cameras and microphones (via ffmpeg's DirectShow listing) and screens."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

from .model import ScreenArea
from .winutil import CREATE_NO_WINDOW, list_monitors, virtual_screen

LIST_TIMEOUT_SECONDS = 20
VIDEO_CATEGORY = "{860BB310-5D01-11D0-BD3B-00A0C911CE86}"
AUDIO_CATEGORY = "{33D9A762-90C8-11D0-BD43-00A0C911CE86}"
_DEVICE_LINE = re.compile(r'^(?:\[[^\]]*\]\s*)?"(?P<name>[^"]+)"\s*(?:\((?P<kinds>[^)]*)\))?\s*$')
_ALTERNATIVE = re.compile(r'Alternative name\s+"(?P<alt>[^"]+)"')
_SECTION = re.compile(r"DirectShow (?P<kind>video|audio) devices")


@dataclass(frozen=True)
class Device:
    """A capture device. ``ffmpeg_id`` is what ffmpeg is told to open."""

    name: str
    ffmpeg_id: str
    label: str


@dataclass
class DeviceLists:
    cameras: list[Device] = field(default_factory=list)
    microphones: list[Device] = field(default_factory=list)
    raw_output: str = ""


@dataclass
class _Entry:
    name: str
    kinds: set[str]
    section: str | None
    alternative: str = ""


def parse_dshow_listing(text: str) -> DeviceLists:
    """Parse `ffmpeg -list_devices true -f dshow -i dummy` output.

    Handles every log prefix ffmpeg has used (``[dshow @ ...]`` before 7.0,
    ``[in#0 @ ...]`` since), old section-header listings, multi-type devices
    ``(video, audio)``, and ``(none)`` devices classified by their DirectShow category.
    """
    entries: list[_Entry] = []
    section = None
    for line in text.splitlines():
        header = _SECTION.search(line)
        if header:
            section = header.group("kind")
            continue
        alternative = _ALTERNATIVE.search(line)
        if alternative and entries:
            entries[-1].alternative = alternative.group("alt")
            continue
        device = _DEVICE_LINE.match(line.strip())
        if device:
            kinds = {kind.strip() for kind in (device.group("kinds") or "").split(",") if kind.strip()}
            entries.append(_Entry(device.group("name"), kinds, section))
    return _group(entries, text)


def _kinds_of(entry: _Entry) -> set[str]:
    explicit = entry.kinds & {"video", "audio"}
    if explicit:
        return explicit
    alternative = entry.alternative.upper()
    if VIDEO_CATEGORY in alternative or alternative.startswith("@DEVICE_PNP_"):
        return {"video"}
    if AUDIO_CATEGORY in alternative:
        return {"audio"}
    return {entry.section} if entry.section else set()


def _group(entries: list[_Entry], raw: str) -> DeviceLists:
    result = DeviceLists(raw_output=raw)
    for entry in entries:
        kinds = _kinds_of(entry)
        if "video" in kinds:
            _append_unique(result.cameras, entry)
        if "audio" in kinds:
            _append_unique(result.microphones, entry)
    return result


def _append_unique(devices: list[Device], entry: _Entry) -> None:
    ffmpeg_id = entry.alternative or entry.name
    if any(device.ffmpeg_id == ffmpeg_id for device in devices):
        return
    same_name = sum(1 for device in devices if device.name == entry.name)
    label = entry.name if same_name == 0 else f"{entry.name} ({same_name + 1})"
    devices.append(Device(entry.name, ffmpeg_id, label))


def list_av_devices(ffmpeg: str) -> DeviceLists:
    command = [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
    try:
        run = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=LIST_TIMEOUT_SECONDS,
            creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as error:
        return DeviceLists(raw_output=f"device listing failed: {error!r}")
    return parse_dshow_listing(run.stderr)


def _relation(monitor: ScreenArea, primary: ScreenArea) -> str:
    if monitor.x >= primary.x + primary.width:
        return "right of primary"
    if monitor.x + monitor.width <= primary.x:
        return "left of primary"
    if monitor.y + monitor.height <= primary.y:
        return "above primary"
    if monitor.y >= primary.y + primary.height:
        return "below primary"
    return "overlaps primary"


def describe_screens(monitors: list[ScreenArea], desktop: ScreenArea) -> list[ScreenArea]:
    """Number monitors left to right and label them so the user can tell them apart."""
    ordered = sorted(monitors, key=lambda m: (m.x, m.y))
    if len(ordered) <= 1:
        only = ordered[0] if ordered else desktop
        return [ScreenArea(only.x, only.y, only.width, only.height, f"Screen 1 - {only.width}x{only.height}", True)]
    primary = next((m for m in ordered if m.x == 0 and m.y == 0), ordered[0])
    choices = [ScreenArea(desktop.x, desktop.y, desktop.width, desktop.height, f"All screens - {desktop.width}x{desktop.height}")]
    for number, monitor in enumerate(ordered, start=1):
        is_primary = monitor is primary
        where = "primary" if is_primary else _relation(monitor, primary)
        label = f"Screen {number} - {monitor.width}x{monitor.height} ({where})"
        choices.append(ScreenArea(monitor.x, monitor.y, monitor.width, monitor.height, label, is_primary))
    return choices


def screen_choices(fallback_size: tuple[int, int]) -> list[ScreenArea]:
    """``All screens`` (only when there are several) followed by each monitor."""
    desktop = virtual_screen()
    if desktop is None:
        width, height = fallback_size
        desktop = ScreenArea(0, 0, width, height)
    return describe_screens(list_monitors(), desktop)


def default_screen(choices: list[ScreenArea]) -> ScreenArea:
    return next((choice for choice in choices if choice.is_primary), choices[0])
