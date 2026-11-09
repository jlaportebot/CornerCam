"""Temporary CI benchmark: how smooth is each capture method / encoder on a real Windows desktop?

An animated full-screen window changes colour every ~16 ms. Each recording is decoded and
we count frames identical to the previous one (a repeat = a visible stutter at 30 fps).
"""
import ctypes
import os
import re
import subprocess
import sys
import time
import tkinter as tk
from ctypes import wintypes

ctypes.windll.shcore.SetProcessDpiAwareness(2)
FFMPEG = os.environ["CORNERCAM_FFMPEG"]
FPS = 30
SECONDS = 6
user32 = ctypes.windll.user32


class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD), ("dmDriverVersion", wintypes.WORD),
                ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
                ("dmPositionX", wintypes.LONG), ("dmPositionY", wintypes.LONG), ("dmDisplayOrientation", wintypes.DWORD),
                ("dmDisplayFixedOutput", wintypes.DWORD), ("dmColor", wintypes.SHORT), ("dmDuplex", wintypes.SHORT),
                ("dmYResolution", wintypes.SHORT), ("dmTTOption", wintypes.SHORT), ("dmCollate", wintypes.SHORT),
                ("dmFormName", wintypes.WCHAR * 32), ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD), ("dmDisplayFlags", wintypes.DWORD),
                ("dmDisplayFrequency", wintypes.DWORD), ("rest", ctypes.c_byte * 64)]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


def set_resolution(device, width, height):
    mode = DEVMODEW()
    mode.dmSize = ctypes.sizeof(DEVMODEW) - 64
    mode.dmPelsWidth, mode.dmPelsHeight = width, height
    mode.dmFields = 0x80000 | 0x100000
    result = user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 0x1 | 0x4, None)  # UPDATEREGISTRY|GLOBAL? use 0x1
    print("ChangeDisplaySettingsEx", device, width, height, "->", result)


def monitors():
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, _dc, rect, _data):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        user32.GetMonitorInfoW(hmon, ctypes.byref(info))
        r = info.rcMonitor
        found.append({"hmonitor": int(hmon), "device": info.szDevice, "x": r.left, "y": r.top,
                      "w": r.right - r.left, "h": r.bottom - r.top, "primary": bool(info.dwFlags & 1)})
        return True

    user32.EnumDisplayMonitors(None, None, proto(cb), 0)
    return found


def screen_input(method, mon, output_idx, scale=""):
    if method == "gdigrab":
        return ["-f", "gdigrab", "-framerate", str(FPS), "-offset_x", str(mon["x"]), "-offset_y", str(mon["y"]),
                "-video_size", f"{mon['w']}x{mon['h']}", "-i", "desktop"]
    if method == "ddagrab":
        return ["-f", "lavfi", "-i", f"ddagrab=output_idx={output_idx}:framerate={FPS},hwdownload,format=bgra"]
    if method == "gfxcapture":
        return ["-init_hw_device", "d3d11va=warp:,vendor_id=0x1414", "-filter_hw_device", "warp",
                "-filter_complex", f"gfxcapture=hmonitor={mon['hmonitor']}:max_framerate={FPS},hwdownload,format=bgra{scale}[v]", "-map", "[v]"]
    raise ValueError(method)


def analyse(path):
    data = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-vf", "scale=4:4:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          capture_output=True).stdout
    frames = [data[i:i + 48] for i in range(0, len(data) - 47, 48)]
    repeats, run, longest = 0, 0, 0
    for prev, cur in zip(frames, frames[1:]):
        if sum(abs(a - b) for a, b in zip(prev, cur)) < 24:
            repeats += 1
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return len(frames), repeats, longest


class Animator:
    def __init__(self, mons):
        self.root = tk.Tk()
        self.root.withdraw()
        self.windows = []
        for m in mons:
            w = tk.Toplevel(self.root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.geometry(f"{m['w']}x{m['h']}+{m['x']}+{m['y']}")
            self.windows.append(w)
        self.ticks = 0
        self.root.after(16, self.tick)

    def tick(self):
        self.ticks += 1
        n = self.ticks
        colour = f"#{(n * 67) % 256:02x}{(n * 151) % 256:02x}{(n * 29) % 256:02x}"
        for w in self.windows:
            w.configure(bg=colour)
        self.root.after(16, self.tick)

    def pump_while(self, process):
        start, ticks0 = time.monotonic(), self.ticks
        while process.poll() is None:
            self.root.update()
            time.sleep(0.002)
        elapsed = time.monotonic() - start
        return (self.ticks - ticks0) / elapsed if elapsed else 0


def run(anim, label, args, outfile):
    cmd = [FFMPEG, "-hide_banner", "-y", *args, "-t", str(SECONDS), outfile]
    proc = subprocess.Popen(cmd, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    import threading
    err = []
    threading.Thread(target=lambda: err.append(proc.stderr.read().decode("utf-8", "replace")), daemon=True).start()
    anim_rate = anim.pump_while(proc)
    time.sleep(0.3)
    log = err[0] if err else ""
    stats = re.findall(r"frame=\s*(\d+).*?speed=\s*([\d.]+|N/A)x?", log)
    dup = re.findall(r"dup=(\d+)", log)
    drop = re.findall(r"drop=(\d+)", log)
    if proc.returncode != 0 or not os.path.exists(outfile):
        print(f"{label:58s} FAILED rc={proc.returncode}: {log.strip()[-300:]!r}")
        return
    total, repeats, longest = analyse(outfile)
    print(f"{label:58s} frames={total:4d} repeats={repeats:4d} ({100 * repeats / max(total, 1):5.1f}%) "
          f"longest_freeze={longest:3d} dup={dup[-1] if dup else '?'} drop={drop[-1] if drop else '?'} "
          f"speed={stats[-1][1] if stats else '?'} anim={anim_rate:.0f}/s")
    os.remove(outfile)


def main():
    print("CPU count:", os.cpu_count())
    mons = monitors()
    virtual = next(m for m in mons if not m["primary"])
    set_resolution(virtual["device"], int(sys.argv[1]), int(sys.argv[2]))
    time.sleep(3)
    mons = monitors()
    print(mons)
    anim = Animator(mons)
    for _ in range(50):
        anim.root.update()
        time.sleep(0.02)
    enc = {
        "x264 veryfast": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"],
        "x264 ultrafast": ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p"],
    }
    for mon_index, mon in enumerate(mons):
        name = f"{'primary' if mon['primary'] else 'virtual'} {mon['w']}x{mon['h']}"
        for method in ("gdigrab", "gfxcapture"):
            for out_idx in (0,):
                for enc_name, enc_args in enc.items():
                    for scale in ("orig", "1080p"):
                        vf = []
                        if scale == "1080p" and mon["h"] > 1080:
                            vf = ["-vf", "scale=-2:1080"]
                        if scale == "1080p" and not vf:
                            continue
                        label = f"{name} {method}{out_idx if method == 'ddagrab' else ''} {enc_name} {scale}"
                        if method == "gfxcapture":
                            args = screen_input(method, mon, out_idx, ",scale=-2:1080" if vf else "")
                        else:
                            args = screen_input(method, mon, out_idx) + vf
                        args += ["-fps_mode", "cfr", "-r", str(FPS)] + enc_args
                        run(anim, label, args, f"bench_{mon_index}.mkv")
    # raw capture speed only (no encode): can the capture method itself hit 30 fps?
    for mon_index, mon in enumerate(mons):
        for method in ("gdigrab", "gfxcapture"):
            label = f"CAPTURE ONLY {mon['w']}x{mon['h']} {method} -> rawvideo null"
            args = screen_input(method, mon, 0) + ["-fps_mode", "passthrough", "-c:v", "rawvideo", "-f", "null"]
            cmd_out = "-"
            proc_args = args
            run(anim, label, proc_args[:-2] + ["-c:v", "ffv1", "-level", "1", "-g", "1"], f"cap_{mon_index}.mkv")


main()
