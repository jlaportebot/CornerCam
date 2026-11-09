"""Temporary CI probe: dump raw device + monitor info from a real Windows runner."""
import ctypes
import os
import subprocess
import sys
import time

sys.path.insert(0, os.getcwd())
ffmpeg = os.environ["CORNERCAM_FFMPEG"]

print("=== RAW dshow listing (repr per line)")
run = subprocess.run([ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"], capture_output=True)
for line in run.stderr.decode("utf-8", "replace").splitlines():
    print(repr(line))

from cornercam.devices import list_av_devices  # noqa: E402

print("=== parsed by current code:", list_av_devices(ffmpeg))

print("=== monitors (process DPI-unaware)")
from cornercam import winutil  # noqa: E402

print(winutil.virtual_screen(), winutil.list_monitors())
ctypes.windll.shcore.SetProcessDpiAwareness(2)
print("=== monitors (per-monitor aware)")
print(winutil.virtual_screen(), winutil.list_monitors())
