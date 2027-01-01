"""Persists the user's choices as JSON."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields

from .model import Corner


def app_data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "CornerCam")


def settings_path() -> str:
    return os.path.join(app_data_dir(), "settings.json")


def device_scan_log_path() -> str:
    """Raw ffmpeg device listing from the last scan, for troubleshooting."""
    return os.path.join(app_data_dir(), "device-scan.log")


def default_output_dir() -> str:
    return os.path.join(os.path.expanduser("~"), "Videos", "CornerCam")


@dataclass
class Settings:
    camera: str = ""
    microphone: str = ""
    screen: str = ""
    corner: str = Corner.BOTTOM_RIGHT.value
    camera_percent: int = 22
    fps: int = 30
    output_height: int = 0
    mirror_camera: bool = True
    minimize_on_record: bool = True
    output_dir: str = ""

    def corner_enum(self) -> Corner:
        try:
            return Corner(self.corner)
        except ValueError:
            return Corner.BOTTOM_RIGHT


def _usable_values(raw: object) -> dict:
    """Only the known keys whose value has the expected type (the file may be hand edited)."""
    if not isinstance(raw, dict):
        return {}
    types = {item.name: type(item.default) for item in fields(Settings)}
    return {key: value for key, value in raw.items() if type(value) is types.get(key)}


def load_settings(path: str | None = None) -> Settings:
    path = path or settings_path()
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return Settings(output_dir=default_output_dir())
    settings = Settings(**_usable_values(raw))
    settings.output_dir = settings.output_dir or default_output_dir()
    return settings


def save_settings(settings: Settings, path: str | None = None) -> None:
    path = path or settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(asdict(settings), handle, indent=2)
