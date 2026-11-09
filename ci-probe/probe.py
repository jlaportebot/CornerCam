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

print("=== ffmpeg DPI awareness (2 = per-monitor)")
proc = subprocess.Popen([ffmpeg, "-hide_banner", "-f", "lavfi", "-i", "nullsrc", "-f", "null", "-"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
time.sleep(1.5)
handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, proc.pid)
value = ctypes.c_int(-1)
hr = ctypes.windll.shcore.GetProcessDpiAwareness(handle, ctypes.byref(value))
print("hr", hr, "awareness", value.value)
proc.kill()
