"""System-wide start/stop hotkey (Windows RegisterHotKey)."""

from __future__ import annotations

import queue
import threading

from .winutil import IS_WINDOWS

VK_F9 = 0x78
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
HOTKEY_ID = 1


class GlobalHotkey:
    """Posts ``True`` to ``events`` each time F9 is pressed, from any application."""

    def __init__(self) -> None:
        self.events: queue.Queue[bool] = queue.Queue()
        self.registered = False
        self._thread_id = 0
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        if not IS_WINDOWS:
            return False
        ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(timeout=2)
        return self.registered

    def _loop(self, ready: threading.Event) -> None:
        import ctypes
        from ctypes import wintypes

        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()
        self.registered = bool(user32.RegisterHotKey(None, HOTKEY_ID, MOD_NOREPEAT, VK_F9))
        ready.set()
        message = wintypes.MSG()
        while self.registered and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                self.events.put(True)
        if self.registered:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def stop(self) -> None:
        if not (IS_WINDOWS and self._thread_id):
            return
        import ctypes

        ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
