"""Flashes each monitor's number on that monitor, matching the "Screen N" labels."""

from __future__ import annotations

import tkinter as tk

from .model import ScreenArea
from .theme import ACCENT

IDENTIFY_MS = 2500
IDENTIFY_SIZE = 240


def flash_numbers(root: tk.Misc, monitors: list[ScreenArea]) -> None:
    for number, area in enumerate(monitors, start=1):
        badge = tk.Toplevel(root)
        badge.overrideredirect(True)
        badge.attributes("-topmost", True)
        x = area.x + (area.width - IDENTIFY_SIZE) // 2
        y = area.y + (area.height - IDENTIFY_SIZE) // 2
        badge.geometry(f"{IDENTIFY_SIZE}x{IDENTIFY_SIZE}+{x}+{y}")
        tk.Label(badge, text=str(number), font=("Segoe UI", 110, "bold"), bg=ACCENT, fg="white").pack(expand=True, fill="both")
        root.after(IDENTIFY_MS, badge.destroy)
