"""Finds cameras and microphones (via ffmpeg's DirectShow listing) and screens."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

from .model import AudioFormat, Device, ScreenArea
from .winutil import CREATE_NO_WINDOW, list_monitors, virtual_screen

LIST_TIMEOUT_SECONDS = 20
PREFERRED_RATES = (48000, 44100)
PREFERRED_BITS = 16
PREFERRED_CHANNELS = (2, 1)
VIDEO_CATEGORY = "{860BB310-5D01-11D0-BD3B-00A0C911CE86}"
AUDIO_CATEGORY = "{33D9A762-90C8-11D0-BD43-00A0C911CE86}"
_DEVICE_LINE = re.compile(r'^(?:\[[^\]]*\]\s*)?"(?P<name>[^"]+)"\s*(?:\((?P<kinds>[^)]*)\))?\s*$')
_ALTERNATIVE = re.compile(r'Alternative name\s+"(?P<alt>[^"]+)"')
_SECTION = re.compile(r"DirectShow (?P<kind>video|audio) devices")
_AUDIO_OPTION = re.compile(r"ch=\s*(?P<channels>\d+),\s*bits=\s*(?P<bits>\d+),\s*rate=\s*(?P<rate>\d+)")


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
    """Same-named devices are told apart by ffmpeg's ``-*_device_number``."""
    number = sum(1 for device in devices if device.name == entry.name)
    label = entry.name if number == 0 else f"{entry.name} ({number + 1})"
    devices.append(Device(entry.name, number, label))


def _run_ffmpeg(command: list[str]) -> str:
    """Run a short ffmpeg query and return its log (stderr)."""
    try:
        run = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=LIST_TIMEOUT_SECONDS,
            creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"ffmpeg query failed: {error!r}"
    return run.stderr


def list_av_devices(ffmpeg: str) -> DeviceLists:
    return parse_dshow_listing(_run_ffmpeg([ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]))


def parse_audio_options(text: str) -> list[AudioFormat]:
    """Formats from `ffmpeg -list_options true -f dshow -i audio=NAME`."""
    found: list[AudioFormat] = []
    for match in _AUDIO_OPTION.finditer(text):
        audio_format = AudioFormat(int(match.group("channels")), int(match.group("bits")), int(match.group("rate")))
        if audio_format not in found:
            found.append(audio_format)
    return found


def choose_audio_format(formats: list[AudioFormat]) -> AudioFormat | None:
    """Prefer 48 kHz then 44.1 kHz, 16-bit, stereo then mono; else the best rate on offer."""
    for rate in PREFERRED_RATES:
        for channels in PREFERRED_CHANNELS:
            wanted = AudioFormat(channels, PREFERRED_BITS, rate)
            if wanted in formats:
                return wanted
    if not formats:
        return None
    return max(formats, key=lambda f: (f.bits == PREFERRED_BITS, f.rate, f.channels in PREFERRED_CHANNELS))


def probe_audio_format(ffmpeg: str, microphone: Device) -> AudioFormat | None:
    """Ask the driver which formats the microphone supports and pick one."""
    number = ["-audio_device_number", str(microphone.number)] if microphone.number else []
    command = [ffmpeg, "-hide_banner", "-list_options", "true", "-f", "dshow", *number, "-i", f"audio={microphone.name}"]
    return choose_audio_format(parse_audio_options(_run_ffmpeg(command)))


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
