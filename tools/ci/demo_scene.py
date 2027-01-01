"""CI only: neutral moving pictures for the demo recording (no text, names or paths).

python demo_scene.py stage    covers the primary screen with an animation
python demo_scene.py camera   feeds the Unity Capture virtual webcam a cartoon face
"""

from __future__ import annotations

import math
import sys
import time
import tkinter as tk

from cornercam.winutil import set_dpi_aware

FRAME_MS = 33
# 16:9 to match Unity Capture's output, otherwise it pads the picture with black bars
CAMERA_SIZE = (640, 360)
DRAWING_HEIGHT = 480
CAMERA_FPS = 30
CAMERA_DEVICE = "Unity Video Capture"
BACKGROUND = "#101a33"
ORB_COLOURS = ("#ff6b6b", "#ffd166", "#06d6a0", "#4cc9f0", "#b388ff", "#f78c6b")
ORB_RADIUS = 60
BAR_COUNT = 24


def _move(canvas: tk.Canvas, orbs: list[int], bars: list[int], started: float) -> None:
    t = time.monotonic() - started
    width, height = canvas.winfo_width(), canvas.winfo_height()
    for index, orb in enumerate(orbs):
        angle = t * 0.7 + index * math.tau / len(orbs)
        x = width / 2 + math.cos(angle) * width * 0.3
        y = height * 0.4 + math.sin(angle * 2) * height * 0.22
        canvas.coords(orb, x - ORB_RADIUS, y - ORB_RADIUS, x + ORB_RADIUS, y + ORB_RADIUS)
    step = width / BAR_COUNT
    for index, bar in enumerate(bars):
        level = height * (0.08 + 0.07 * math.sin(t * 3 + index / 2))
        canvas.coords(bar, index * step + 6, height - level, (index + 1) * step - 6, height)
    canvas.after(FRAME_MS, _move, canvas, orbs, bars, started)


def stage() -> None:
    set_dpi_aware()
    root = tk.Tk()
    root.overrideredirect(True)
    root.geometry(f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0")
    root.attributes("-topmost", True)
    canvas = tk.Canvas(root, bg=BACKGROUND, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    orbs = [canvas.create_oval(0, 0, 0, 0, fill=colour, outline="") for colour in ORB_COLOURS]
    bars = [canvas.create_rectangle(0, 0, 0, 0, fill="#2b3a67", outline="") for _ in range(BAR_COUNT)]
    root.after(FRAME_MS, _move, canvas, orbs, bars, time.monotonic())
    root.mainloop()


def _face(grid_x, grid_y, t: float):
    import numpy as np

    width, height = CAMERA_SIZE
    frame = np.empty((height, width, 3), dtype=np.uint8)
    frame[:] = (58, 86, 140)
    x = width / 2 + math.sin(t * 1.3) * 60
    y = height / 2 + math.sin(t * 2.1) * 14

    scale = height / DRAWING_HEIGHT

    def ellipse(dx, dy, rx, ry, colour):
        cx, cy = x + dx * scale, y + dy * scale
        frame[((grid_x - cx) / (rx * scale)) ** 2 + ((grid_y - cy) / (ry * scale)) ** 2 <= 1] = colour

    ellipse(0, 260, 190, 130, (6, 214, 160))
    ellipse(0, 0, 120, 145, (255, 205, 160))
    ellipse(0, -105, 128, 62, (74, 48, 40))
    blink = 3 if t % 3 < 0.15 else 14
    for side in (-45, 45):
        ellipse(side, -20, 12, blink, (35, 30, 45))
    ellipse(0, 65, 38, 8 + 12 * abs(math.sin(t * 5)), (150, 55, 70))
    return frame


def camera() -> None:
    import numpy as np
    import pyvirtualcam

    width, height = CAMERA_SIZE
    grid_y, grid_x = np.mgrid[0:height, 0:width]
    started = time.monotonic()
    with pyvirtualcam.Camera(width, height, CAMERA_FPS, backend="unitycapture", device=CAMERA_DEVICE) as feed:
        while True:
            feed.send(_face(grid_x, grid_y, time.monotonic() - started))
            feed.sleep_until_next_frame()


if __name__ == "__main__":
    {"stage": stage, "camera": camera}[sys.argv[1]]()
