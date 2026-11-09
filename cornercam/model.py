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
class RecordingConfig:
    area: ScreenArea
    camera: str | None = None
    microphone: str | None = None
    corner: Corner = Corner.BOTTOM_RIGHT
    camera_percent: int = 22
    fps: int = 30
    output_height: int = 0
    mirror_camera: bool = True
    margin_px: int = 24
