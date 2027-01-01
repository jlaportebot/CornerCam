"""CI only: screenshot the built app's window and record a short sample with it.

python tools/ci/demo_media.py CornerCam.exe ffmpeg.exe OUTPUT_DIR
"""

from __future__ import annotations

import contextlib
import ctypes
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from cornercam import __version__  # noqa: E402
from cornercam.winutil import set_dpi_aware  # noqa: E402

# A neutral folder: the app shows and stores this path, so it must not contain a user name.
VIDEO_DIR = r"C:\Users\Public\Videos\CornerCam"
WINDOW_TITLE = f"CornerCam {__version__}"
SAMPLE_SECONDS = 12
SCAN_SECONDS = 10
TIMEOUT_SECONDS = 60
FRAME_TIMES = (1, 6, 11)
VK_F9, KEY_UP = 0x78, 0x2
WM_CLOSE, SW_HIDE, HWND_TOPMOST = 0x10, 0, -1
SWP_NOSIZE = 0x1
DWMWA_EXTENDED_FRAME_BOUNDS = 9
WINDOW_POSITION = (360, 120)


def _user32():
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
    return user32


def wait_for(description: str, condition):
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.2)
    raise SystemExit(f"timed out waiting for {description}")


@contextlib.contextmanager
def running(command: list[str], env: dict | None = None):
    process = subprocess.Popen(command, env=env)
    try:
        yield process
    finally:
        # /T also ends the child process of a one-file executable
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)


@contextlib.contextmanager
def app_window(exe: str, env: dict):
    with running([exe], env):
        window = wait_for("the CornerCam window", lambda: _user32().FindWindowW(None, WINDOW_TITLE))
        time.sleep(SCAN_SECONDS)
        yield window
        _user32().PostMessageW(window, WM_CLOSE, 0, 0)
        wait_for("the window to close", lambda: not _user32().IsWindow(window))


def write_settings(appdata: str) -> None:
    os.makedirs(os.path.join(appdata, "CornerCam"), exist_ok=True)
    os.makedirs(VIDEO_DIR, exist_ok=True)
    settings = {
        "camera": "Unity Video Capture",
        "microphone": "CABLE Output (VB-Audio Virtual Cable)",
        "output_dir": VIDEO_DIR,
        "camera_percent": 24,
    }
    with open(os.path.join(appdata, "CornerCam", "settings.json"), "w", encoding="utf-8") as handle:
        json.dump(settings, handle)


def screenshot(ffmpeg: str, window: int, destination: str) -> None:
    user32 = _user32()
    user32.SetWindowPos(window, HWND_TOPMOST, *WINDOW_POSITION, 0, 0, SWP_NOSIZE)
    time.sleep(1)
    rect = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(window), DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect))
    # one pixel inside the frame, so nothing behind the window shows at its edges
    rect.left, rect.top, rect.right, rect.bottom = rect.left + 1, rect.top + 1, rect.right - 1, rect.bottom - 1
    command = [
        ffmpeg, "-v", "error", "-y", "-f", "gdigrab", "-draw_mouse", "0",
        "-offset_x", str(rect.left), "-offset_y", str(rect.top),
        "-video_size", f"{rect.right - rect.left}x{rect.bottom - rect.top}", "-i", "desktop",
        "-frames:v", "1", "-update", "1", destination,
    ]  # fmt: skip
    subprocess.run(command, check=True)


def press_f9() -> None:
    _user32().keybd_event(VK_F9, 0, 0, 0)
    _user32().keybd_event(VK_F9, 0, KEY_UP, 0)


def finished_recording() -> str | None:
    if glob.glob(os.path.join(VIDEO_DIR, "*.mkv")):
        return None
    return next(iter(glob.glob(os.path.join(VIDEO_DIR, "*.mp4"))), None)


def record_sample(window: int, destination: str) -> None:
    press_f9()
    wait_for("recording to start (window minimizes)", lambda: _user32().IsIconic(window))
    time.sleep(SAMPLE_SECONDS)
    press_f9()
    path = wait_for("the finished MP4", finished_recording)
    wait_for("the window to come back", lambda: not _user32().IsIconic(window))
    shutil.copy(path, destination)


def extract_frames(ffmpeg: str, video: str, folder: str) -> None:
    for second in FRAME_TIMES:
        output = os.path.join(folder, f"frame-{second:02d}s.png")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", str(second), "-i", video, "-frames:v", "1", output], check=True)


def capture(exe: str, ffmpeg: str, folder: str, env: dict) -> None:
    with app_window(exe, {**env, "CORNERCAM_SHOW_IN_CAPTURE": "1"}) as window:
        screenshot(ffmpeg, window, os.path.join(folder, "app.png"))
    sample = os.path.join(folder, "sample.mp4")
    with app_window(exe, env) as window:
        record_sample(window, sample)
    extract_frames(ffmpeg, sample, folder)


def main(exe: str, ffmpeg: str, folder: str) -> None:
    set_dpi_aware()
    os.makedirs(folder, exist_ok=True)
    user32 = _user32()
    user32.ShowWindow(user32.FindWindowW("Shell_TrayWnd", None), SW_HIDE)
    scene = os.path.join(ROOT, "tools", "ci", "demo_scene.py")
    env = {**os.environ, "PYTHONPATH": ROOT}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as appdata:
        write_settings(appdata)
        with running([sys.executable, scene, "stage"], env), running([sys.executable, scene, "camera"], env):
            time.sleep(3)
            user32.SetCursorPos(200, 200)
            capture(os.path.abspath(exe), ffmpeg, folder, {**env, "APPDATA": appdata})


if __name__ == "__main__":
    main(*sys.argv[1:4])
