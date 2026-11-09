"""Windows-only helpers. Every function degrades to a no-op elsewhere."""

from __future__ import annotations

import subprocess
import sys

from .model import ScreenArea

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WDA_EXCLUDEFROMCAPTURE = 0x11
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79


def set_dpi_aware() -> None:
    """Make Windows report physical pixels so screen coordinates match gdigrab."""
    if not IS_WINDOWS:
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        ctypes.windll.user32.SetProcessDPIAware()


def exclude_window_from_capture(hwnd: int) -> bool:
    """Hide a window from screen capture (Windows 10 2004+). Returns True on success."""
    if not IS_WINDOWS:
        return False
    import ctypes

    user32 = ctypes.windll.user32
    top_level = user32.GetParent(hwnd) or hwnd
    return bool(user32.SetWindowDisplayAffinity(top_level, WDA_EXCLUDEFROMCAPTURE))


def virtual_screen() -> ScreenArea | None:
    if not IS_WINDOWS:
        return None
    import ctypes

    metric = ctypes.windll.user32.GetSystemMetrics
    x, y = metric(SM_XVIRTUALSCREEN), metric(SM_YVIRTUALSCREEN)
    width, height = metric(SM_CXVIRTUALSCREEN), metric(SM_CYVIRTUALSCREEN)
    return ScreenArea(x, y, width, height, "All screens")


def list_monitors() -> list[ScreenArea]:
    if not IS_WINDOWS:
        return []
    import ctypes
    from ctypes import wintypes

    found: list[ScreenArea] = []

    def on_monitor(_monitor, _dc, rect, _data):
        r = rect.contents
        label = f"Screen {len(found) + 1} ({r.right - r.left}x{r.bottom - r.top})"
        found.append(ScreenArea(r.left, r.top, r.right - r.left, r.bottom - r.top, label))
        return True

    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(on_monitor), 0)
    return found
