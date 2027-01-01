"""Plain data types shared by the command builder, recorder and GUI."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Corner(Enum):
    TOP_LEFT = "top-left"
    TOP_RIGHT = "top-right"
    BOTTOM_LEFT = "bottom-left"
    BOTTOM_RIGHT = "bottom-right"


@dataclass(frozen=True)
class ScreenArea:
    """A rectangle of the virtual desktop in physical pixels."""

    x: int
    y: int
    width: int
    height: int
    label: str = ""
    is_primary: bool = False


@dataclass(frozen=True)
class Device:
    """A DirectShow capture device.

    ffmpeg opens devices by friendly name; ``number`` picks between devices that
    share a name (two identical USB webcams). Unique "alternative" moniker names
    are not used because ffmpeg rejects them for audio devices (verified on 7.1/9.0).
    """

    name: str
    number: int = 0
    label: str = ""

    @property
    def display_name(self) -> str:
        return self.label or self.name


@dataclass(frozen=True)
class AudioFormat:
    channels: int
    bits: int
    rate: int


@dataclass(frozen=True)
class VideoMode:
    """One camera capture mode. ``fps`` keeps the driver's exact text ("30.0003")."""

    width: int
    height: int
    fps: str
    codec: str = ""
    pixel_format: str = ""


@dataclass(frozen=True)
class RecordingConfig:
    area: ScreenArea
    camera: Device | None = None
    microphone: Device | None = None
    microphone_format: AudioFormat | None = None
    corner: Corner = Corner.BOTTOM_RIGHT
    camera_percent: int = 22
    fps: int = 30
    output_height: int = 0
    mirror_camera: bool = True
    margin_px: int = 24
    camera_mode: VideoMode | None = None
