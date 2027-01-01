"""Windows-only helpers. Every function degrades to a no-op elsewhere."""

from __future__ import annotations

import os
import subprocess
import sys

from .model import ScreenArea

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WDA_EXCLUDEFROMCAPTURE = 0x11
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
SM_CMONITORS = 80
PROCESS_PER_MONITOR_DPI_AWARE = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def set_dpi_aware() -> None:
    """Make Windows report physical pixels so screen coordinates match gdigrab.

    Must run before the first window is created. The bundled ffmpeg.exe carries a
    per-monitor DPI-aware manifest, so both processes use the same pixel grid on
    scaled (125%, 150%...) and mixed-DPI multi-monitor setups.
    """
    if not IS_WINDOWS:
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE)
    except (OSError, AttributeError):
        ctypes.windll.user32.SetProcessDPIAware()


def set_window_icon(window) -> None:
    """Use the app icon (bundled into the exe) instead of Tk's feather."""
    if not IS_WINDOWS:
        return
    root = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icon = os.path.join(root, "assets", "cornercam.ico")
    if os.path.isfile(icon):
        window.iconbitmap(default=icon)


def process_dpi_awareness(pid: int) -> int | None:
    """0 unaware, 1 system aware, 2 per-monitor aware; None if it cannot be read."""
    if not IS_WINDOWS:
        return None
    import ctypes

    handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        value = ctypes.c_int(-1)
        result = ctypes.windll.shcore.GetProcessDpiAwareness(handle, ctypes.byref(value))
        return value.value if result == 0 else None
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def monitor_count() -> int:
    if not IS_WINDOWS:
        return 0
    import ctypes

    return ctypes.windll.user32.GetSystemMetrics(SM_CMONITORS)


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
    return ScreenArea(x, y, width, height)


def list_monitors() -> list[ScreenArea]:
    if not IS_WINDOWS:
        return []
    import ctypes
    from ctypes import wintypes

    found: list[ScreenArea] = []

    def on_monitor(_monitor, _dc, rect, _data):
        r = rect.contents
        found.append(ScreenArea(r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(on_monitor), 0)
    return found
