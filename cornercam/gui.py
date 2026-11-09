"""The CornerCam window."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__
from .devices import DeviceLists, default_screen, list_av_devices, screen_choices
from .ffmpeg_locator import find_ffmpeg
from .hotkey import GlobalHotkey
from .model import Corner, Device, RecordingConfig, ScreenArea
from .preflight import PreflightError, preflight
from .privacy import CAMERA, open_privacy_settings
from .recorder import Recorder, RecorderError, render_preview
from .settings import Settings, device_scan_log_path, load_settings, save_settings
from .theme import ACCENT, BG, MUTED, apply_theme
from .winutil import exclude_window_from_capture, set_dpi_aware

NONE_LABEL = "None"
POLL_MS = 100
FPS_CHOICES = (24, 30, 60)
HEIGHT_CHOICES = {"Original": 0, "1080p": 1080, "720p": 720}
PREVIEW_CANVAS = (480, 270)
IDENTIFY_MS = 2500
IDENTIFY_SIZE = 240
NO_DEVICE_HINT = (
    "If your laptop camera or microphone is missing: close apps that may be using it (Teams, Zoom, Camera), "
    "check Settings > Privacy & security > Camera / Microphone, then press Refresh devices."
)
CORNER_LABELS = {
    Corner.TOP_LEFT: "Top left",
    Corner.TOP_RIGHT: "Top right",
    Corner.BOTTOM_LEFT: "Bottom left",
    Corner.BOTTOM_RIGHT: "Bottom right",
}


def format_clock(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


class CornerCamApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} {__version__}")
        self.resizable(False, False)
        apply_theme(self)
        self.settings = load_settings()
        self.ffmpeg = find_ffmpeg()
        self.recorder = Recorder(self.ffmpeg)
        self.hotkey = GlobalHotkey()
        self.results: queue.Queue = queue.Queue()
        self.busy = False
        self.areas: list[ScreenArea] = []
        self.devices = DeviceLists()
        self.camera_choices: dict[str, Device] = {}
        self.mic_choices: dict[str, Device] = {}
        self.preview_image: tk.PhotoImage | None = None
        self._build_vars()
        self._build_layout()
        self._refresh_screens()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(50, self._after_first_paint)
        self._poll_job = self.after(POLL_MS, self._poll)

    def _build_vars(self) -> None:
        s = self.settings
        self.screen_var = tk.StringVar(value=s.screen)
        self.camera_var = tk.StringVar(value=s.camera or NONE_LABEL)
        self.mic_var = tk.StringVar(value=s.microphone or NONE_LABEL)
        self.corner_var = tk.StringVar(value=s.corner_enum().value)
        self.size_var = tk.IntVar(value=s.camera_percent)
        self.mirror_var = tk.BooleanVar(value=s.mirror_camera)
        self.minimize_var = tk.BooleanVar(value=s.minimize_on_record)
        self.fps_var = tk.IntVar(value=s.fps)
        self.height_var = tk.StringVar(value=self._height_label(s.output_height))
        self.dir_var = tk.StringVar(value=s.output_dir)
        self.status_var = tk.StringVar(value="Looking for cameras and microphones...")
        self.timer_var = tk.StringVar(value="00:00:00")

    @staticmethod
    def _height_label(height: int) -> str:
        return next((k for k, v in HEIGHT_CHOICES.items() if v == height), "Original")

    def _build_layout(self) -> None:
        body = ttk.Frame(self, padding=16)
        body.grid()
        ttk.Label(body, text=APP_NAME, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text="Screen + face cam + mic, saved as MP4", style="Muted.TLabel").grid(row=1, column=0, sticky="w")
        self._build_sources(body).grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self._build_camera_box(body).grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self._build_output_box(body).grid(row=4, column=0, sticky="ew", pady=(10, 0))
        self._build_record_row(body).grid(row=5, column=0, sticky="ew", pady=(14, 0))
        ttk.Label(body, textvariable=self.status_var, style="Muted.TLabel", wraplength=470).grid(row=6, column=0, sticky="w", pady=(8, 0))

    def _combo(self, parent, label: str, variable, row: int) -> ttk.Combobox:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=3)
        box = ttk.Combobox(parent, textvariable=variable, state="readonly", width=44)
        box.grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=3)
        return box

    def _build_sources(self, parent) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text="Sources", padding=10)
        self.screen_box = self._combo(frame, "Screen", self.screen_var, 0)
        self.camera_box = self._combo(frame, "Camera", self.camera_var, 1)
        self.mic_box = self._combo(frame, "Microphone", self.mic_var, 2)
        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=1, sticky="e", pady=(6, 0))
        ttk.Button(buttons, text="Identify screens", command=self._identify_screens).grid(row=0, column=0, padx=(0, 6))
        ttk.Button(buttons, text="Refresh devices", command=self._refresh_devices).grid(row=0, column=1)
        return frame

    def _build_camera_box(self, parent) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text="Face cam", padding=10)
        corners = ttk.Frame(frame)
        corners.grid(row=0, column=0, sticky="w")
        for index, corner in enumerate(Corner):
            button = ttk.Radiobutton(
                corners, text=CORNER_LABELS[corner], value=corner.value, variable=self.corner_var, command=self._on_layout_change
            )
            button.grid(row=index // 2, column=index % 2, sticky="w", padx=(0, 14))
        sizing = ttk.Frame(frame)
        sizing.grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(sizing, text="Size").grid(row=0, column=0)
        ttk.Scale(sizing, from_=10, to=40, variable=self.size_var, length=160, command=lambda _v: self._on_layout_change()).grid(
            row=0, column=1, padx=8
        )
        ttk.Checkbutton(sizing, text="Mirror", variable=self.mirror_var).grid(row=0, column=2)
        self.canvas = tk.Canvas(
            frame, width=PREVIEW_CANVAS[0] // 2, height=PREVIEW_CANVAS[1] // 2, bg=BG, highlightthickness=1, highlightbackground=MUTED
        )
        self.canvas.grid(row=0, column=1, rowspan=2, padx=(20, 0))
        ttk.Button(frame, text="Preview frame", command=self._start_preview).grid(row=2, column=1, pady=(6, 0))
        self._draw_layout_sketch()
        return frame

    def _build_output_box(self, parent) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text="Output", padding=10)
        ttk.Label(frame, text="Quality").grid(row=0, column=0, sticky="w")
        row = ttk.Frame(frame)
        row.grid(row=0, column=1, sticky="w", padx=(10, 0))
        ttk.Combobox(row, textvariable=self.height_var, values=list(HEIGHT_CHOICES), state="readonly", width=9).grid(row=0, column=0)
        ttk.Combobox(row, textvariable=self.fps_var, values=list(FPS_CHOICES), state="readonly", width=5).grid(row=0, column=1, padx=6)
        ttk.Label(row, text="fps", style="Muted.TLabel").grid(row=0, column=2)
        ttk.Label(frame, text="Save to").grid(row=1, column=0, sticky="w", pady=(6, 0))
        folder = ttk.Frame(frame)
        folder.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(6, 0))
        ttk.Entry(folder, textvariable=self.dir_var, width=34).grid(row=0, column=0)
        ttk.Button(folder, text="Browse", command=self._browse).grid(row=0, column=1, padx=(6, 0))
        ttk.Checkbutton(frame, text="Minimize while recording (F9 stops)", variable=self.minimize_var).grid(
            row=2, column=1, sticky="w", padx=(10, 0), pady=(6, 0)
        )
        return frame

    def _build_record_row(self, parent) -> ttk.Frame:
        row = ttk.Frame(parent)
        self.record_button = ttk.Button(row, text="Start recording  (F9)", style="Record.TButton", command=self._toggle)
        self.record_button.grid(row=0, column=0, sticky="w")
        ttk.Label(row, textvariable=self.timer_var, style="Timer.TLabel").grid(row=0, column=1, padx=20)
        ttk.Button(row, text="Open folder", command=self._open_folder).grid(row=0, column=2)
        return row

    def _draw_layout_sketch(self) -> None:
        width, height = int(self.canvas["width"]), int(self.canvas["height"])
        box_w, box_h = int(width * self.size_var.get() / 100) + 6, int(height * self.size_var.get() / 100 * 1.2) + 4
        corner = Corner(self.corner_var.get())
        left = corner in (Corner.TOP_LEFT, Corner.BOTTOM_LEFT)
        top = corner in (Corner.TOP_LEFT, Corner.TOP_RIGHT)
        x0 = 6 if left else width - box_w - 6
        y0 = 6 if top else height - box_h - 6
        self.canvas.delete("sketch")
        self.canvas.create_rectangle(x0, y0, x0 + box_w, y0 + box_h, fill="#ff4d4d", outline="", tags="sketch")

    def _on_layout_change(self) -> None:
        if self.preview_image is None:
            self._draw_layout_sketch()

    def _after_first_paint(self) -> None:
        self.update_idletasks()
        exclude_window_from_capture(self.winfo_id())
        if self.hotkey.start():
            self.status_var.set("Press F9 anywhere to start or stop.")
        self._refresh_devices()

    def _refresh_screens(self) -> None:
        self.areas = screen_choices((self.winfo_screenwidth(), self.winfo_screenheight()))
        labels = [a.label for a in self.areas]
        self.screen_box["values"] = labels
        if self.screen_var.get() not in labels:
            self.screen_var.set(default_screen(self.areas).label)

    def _monitor_areas(self) -> list[ScreenArea]:
        return [area for area in self.areas if area.label.startswith("Screen ")]

    def _identify_screens(self) -> None:
        """Flash each monitor's number on that monitor, matching the Screen N labels."""
        self._refresh_screens()
        for number, area in enumerate(self._monitor_areas(), start=1):
            badge = tk.Toplevel(self)
            badge.overrideredirect(True)
            badge.attributes("-topmost", True)
            x = area.x + (area.width - IDENTIFY_SIZE) // 2
            y = area.y + (area.height - IDENTIFY_SIZE) // 2
            badge.geometry(f"{IDENTIFY_SIZE}x{IDENTIFY_SIZE}+{x}+{y}")
            tk.Label(badge, text=str(number), font=("Segoe UI", 110, "bold"), bg=ACCENT, fg="white").pack(expand=True, fill="both")
            self.after(IDENTIFY_MS, badge.destroy)

    def _refresh_devices(self) -> None:
        self._refresh_screens()
        self.status_var.set("Looking for cameras and microphones...")
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self) -> None:
        devices = list_av_devices(self.ffmpeg)
        try:
            os.makedirs(os.path.dirname(device_scan_log_path()), exist_ok=True)
            with open(device_scan_log_path(), "w", encoding="utf-8") as log:
                log.write(devices.raw_output)
        except OSError:
            pass  # the log is a troubleshooting aid only; the scan result still counts
        self.results.put(("devices", devices))

    def _apply_devices(self, devices: DeviceLists) -> None:
        self.devices = devices
        self.camera_choices = {device.display_name: device for device in devices.cameras}
        self.mic_choices = {device.display_name: device for device in devices.microphones}
        self.camera_box["values"] = [NONE_LABEL, *self.camera_choices]
        self.mic_box["values"] = [NONE_LABEL, *self.mic_choices]
        self._pick_default(self.camera_var, list(self.camera_choices))
        self._pick_default(self.mic_var, list(self.mic_choices))
        found = f"Found {len(devices.cameras)} camera(s) and {len(devices.microphones)} microphone(s)."
        if not devices.cameras or not devices.microphones:
            found += " " + NO_DEVICE_HINT
        self.status_var.set(found)

    @staticmethod
    def _pick_default(variable: tk.StringVar, choices: list[str]) -> None:
        if variable.get() in choices:
            return
        variable.set(choices[0] if choices else NONE_LABEL)

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.dir_var.get() or None)
        if chosen:
            self.dir_var.set(chosen)

    def _open_folder(self) -> None:
        folder = self.dir_var.get()
        os.makedirs(folder, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(folder)
        else:
            subprocess.Popen(["xdg-open", folder])

    def _current_config(self) -> RecordingConfig:
        area = next((a for a in self.areas if a.label == self.screen_var.get()), default_screen(self.areas))
        return RecordingConfig(
            area=area,
            camera=self.camera_choices.get(self.camera_var.get()),
            microphone=self.mic_choices.get(self.mic_var.get()),
            corner=Corner(self.corner_var.get()),
            camera_percent=int(self.size_var.get()),
            fps=int(self.fps_var.get()),
            output_height=HEIGHT_CHOICES[self.height_var.get()],
            mirror_camera=self.mirror_var.get(),
        )

    def _save_settings(self) -> None:
        config = self._current_config()
        save_settings(Settings(
            camera=self.camera_var.get(), microphone=self.mic_var.get(), screen=config.area.label,
            corner=config.corner.value, camera_percent=config.camera_percent, fps=config.fps,
            output_height=config.output_height, mirror_camera=config.mirror_camera,
            minimize_on_record=self.minimize_var.get(), output_dir=self.dir_var.get(),
        ))  # fmt: skip

    def _toggle(self) -> None:
        if self.busy or not self.areas:
            return
        self.busy = True
        if self.recorder.is_recording:
            self.status_var.set("Finishing the file...")
            threading.Thread(target=self._stop_worker, daemon=True).start()
            return
        self._save_settings()
        self.status_var.set("Checking camera and microphone...")
        threading.Thread(target=self._start_worker, args=(self._current_config(), self.dir_var.get()), daemon=True).start()

    def _start_worker(self, config: RecordingConfig, folder: str) -> None:
        try:
            checked = preflight(self.ffmpeg, config)
            self.results.put(("started", self.recorder.start(checked, folder)))
        except PreflightError as error:
            self.results.put(("device_error", (str(error), error.capability)))
        except RecorderError as error:
            self.results.put(("error", str(error)))

    def _stop_worker(self) -> None:
        try:
            self.results.put(("saved", self.recorder.stop()))
        except RecorderError as error:
            self.results.put(("error", str(error)))

    def _start_preview(self) -> None:
        if self.busy or self.recorder.is_recording or not self.areas:
            return
        self.status_var.set("Rendering preview...")
        config = self._current_config()
        threading.Thread(target=self._preview_worker, args=(config,), daemon=True).start()

    def _preview_worker(self, config: RecordingConfig) -> None:
        path = os.path.join(tempfile.gettempdir(), "cornercam_preview.png")
        try:
            render_preview(self.ffmpeg, config, path)
            self.results.put(("preview", path))
        except RecorderError as error:
            self.results.put(("error", str(error)))

    def _poll(self) -> None:
        self._drain_hotkey()
        self._drain_results()
        if self.recorder.is_recording:
            self.timer_var.set(format_clock(self.recorder.elapsed_seconds))
        self._poll_job = self.after(POLL_MS, self._poll)

    def destroy(self) -> None:
        """Cancel the poll timer so it cannot fire into a destroyed interpreter."""
        self.after_cancel(self._poll_job)
        super().destroy()

    def _drain_hotkey(self) -> None:
        while not self.hotkey.events.empty():
            self.hotkey.events.get_nowait()
            self._toggle()

    def _drain_results(self) -> None:
        while not self.results.empty():
            kind, payload = self.results.get_nowait()
            getattr(self, f"_on_{kind}")(payload)

    def _on_devices(self, devices: DeviceLists) -> None:
        self._apply_devices(devices)

    def _on_started(self, path: str) -> None:
        self.busy = False
        self.record_button.configure(text="Stop recording  (F9)")
        self.status_var.set(f"Recording to {path}")
        if self.minimize_var.get():
            self.iconify()

    def _on_saved(self, path: str) -> None:
        self.busy = False
        self.record_button.configure(text="Start recording  (F9)")
        self.deiconify()
        self.status_var.set(f"Saved: {path}")

    def _on_error_state(self) -> None:
        self.busy = False
        self.record_button.configure(text="Start recording  (F9)")
        self.deiconify()
        self.status_var.set("Something went wrong. Pick another device or None, then try again.")

    def _on_error(self, message: str) -> None:
        self._on_error_state()
        messagebox.showerror(APP_NAME, message[-1200:])

    def _on_device_error(self, payload: tuple[str, str]) -> None:
        message, capability = payload
        self._on_error_state()
        kind = "camera" if capability == CAMERA else "microphone"
        question = f"{message[-1200:]}\n\nOpen the Windows {kind} privacy settings now?"
        if messagebox.askyesno(APP_NAME, question, icon="warning"):
            open_privacy_settings(capability)

    def _on_preview(self, path: str) -> None:
        self.preview_image = tk.PhotoImage(file=path)
        self.canvas.delete("all")
        factor = max(1, round(self.preview_image.width() / int(self.canvas["width"])))
        self.preview_image = self.preview_image.subsample(factor)
        self.canvas.create_image(0, 0, anchor="nw", image=self.preview_image)
        self.status_var.set("Preview shows exactly what the recording will look like.")

    def _on_close(self) -> None:
        if self.recorder.is_recording and not messagebox.askyesno(APP_NAME, "Recording is running. Stop and save it?"):
            return
        if self.recorder.is_recording:
            self.recorder.stop()
        self._save_settings()
        self.hotkey.stop()
        self.destroy()


def main() -> int:
    set_dpi_aware()
    CornerCamApp().mainloop()
    return 0
