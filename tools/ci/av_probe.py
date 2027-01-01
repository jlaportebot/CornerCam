"""CI only: test signals for measuring smoothness and A/V alignment.

A bar that moves every tick shows frozen frames; a white flash and a beep at the same
wall-clock instants (every other second) show how far camera and sound are from the screen.

python av_probe.py stage|camera|beep
"""

from __future__ import annotations

import sys
import time
import tkinter as tk

from cornercam.winutil import set_dpi_aware

PERIOD_SECONDS = 2.0
FLASH_SECONDS = 0.2
BAR_SPEED = 600
BAR_WIDTH = 60
CAMERA_SIZE = (640, 360)
FPS = 30
AUDIO_RATE = 48000
BEEP_HZ = 1000


def flashing(now: float) -> bool:
    return now % PERIOD_SECONDS < FLASH_SECONDS


def stage() -> None:
    set_dpi_aware()
    root = tk.Tk()
    root.overrideredirect(True)
    width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{width}x{height}+0+0")
    root.attributes("-topmost", True)
    canvas = tk.Canvas(root, bg="#101010", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    flash = canvas.create_rectangle(100, 100, 500, 400, fill="#101010", outline="")
    bar = canvas.create_rectangle(0, 480, BAR_WIDTH, 600, fill="#c0c0c0", outline="")

    def tick() -> None:
        now = time.time()
        left = (now * BAR_SPEED) % (width - BAR_WIDTH)
        canvas.coords(bar, left, 480, left + BAR_WIDTH, 600)
        canvas.itemconfigure(flash, fill="white" if flashing(now) else "#101010")
        root.after(5, tick)

    tick()
    root.mainloop()


def camera() -> None:
    import numpy as np
    import pyvirtualcam

    width, height = CAMERA_SIZE
    with pyvirtualcam.Camera(width, height, FPS, backend="unitycapture", device="Unity Video Capture") as feed:
        while True:
            now = time.time()
            frame = np.full((height, width, 3), 40, dtype=np.uint8)
            if flashing(now):
                frame[: height // 2] = 255
            left = int(now * BAR_SPEED) % (width - BAR_WIDTH)
            frame[height * 3 // 4 :, left : left + BAR_WIDTH] = 192
            feed.send(frame)
            feed.sleep_until_next_frame()


def _cable_input(sounddevice) -> int:
    """The render end of the virtual cable, preferably through WASAPI for steady timing."""
    apis = sounddevice.query_hostapis()
    found = [
        (("WASAPI" not in apis[device["hostapi"]]["name"]), index)
        for index, device in enumerate(sounddevice.query_devices())
        if ("VB-Audio" in device["name"] or "CABLE Input" in device["name"]) and device["max_output_channels"]
    ]
    if not found:
        raise SystemExit(f"no virtual cable playback device among: {[d['name'] for d in sounddevice.query_devices()]}")
    return min(found)[1]


def beep() -> None:
    import numpy as np
    import sounddevice

    anchor = []  # wall time of the first sample; counting samples afterwards avoids jitter
    played = [0]

    def fill(outdata, frames, timing, _status):
        if not anchor:
            anchor.append(time.time() + (timing.outputBufferDacTime - timing.currentTime))
        when = anchor[0] + (played[0] + np.arange(frames)) / AUDIO_RATE
        played[0] += frames
        tone = 0.5 * np.sin(2 * np.pi * BEEP_HZ * when)
        outdata[:] = np.where(when % PERIOD_SECONDS < FLASH_SECONDS, tone, 0)[:, None]

    device = _cable_input(sounddevice)
    with sounddevice.OutputStream(samplerate=AUDIO_RATE, channels=2, device=device, callback=fill, latency="high"):
        while True:
            time.sleep(1)


if __name__ == "__main__":
    {"stage": stage, "camera": camera, "beep": beep}[sys.argv[1]]()
