"""The CornerCam window: state, user actions and the results of background work."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from enum import Enum
from tkinter import filedialog, messagebox

from . import APP_NAME, __version__, layout, tasks
from .devices import DeviceLists, default_screen, screen_choices
from .failures import explain_failure
from .ffmpeg_locator import FfmpegNotFoundError, find_ffmpeg
from .hotkey import GlobalHotkey
from .identify import flash_numbers
from .model import Corner, Device, RecordingConfig, ScreenArea
from .privacy import CAMERA, open_privacy_settings
from .recorder import Recorder
from .settings import Settings, default_output_dir, load_settings, save_settings
from .theme import apply_theme
from .winutil import IS_WINDOWS, exclude_window_from_capture, set_dpi_aware, set_window_icon

NONE_LABEL = "None"
POLL_MS = 100
FIRST_PAINT_MS = 50
MESSAGE_TAIL_CHARS = 1200
SHOW_IN_CAPTURE_ENV = "CORNERCAM_SHOW_IN_CAPTURE"
NO_DEVICE_HINT = (
    "If your laptop camera or microphone is missing: close apps that may be using it (Teams, Zoom, Camera), "
    "check Settings > Privacy & security > Camera / Microphone, then press Refresh devices."
)
HOTKEY_TAKEN_HINT = "F9 is in use by another program, so use the button to start and stop."
MKV_KEPT_NOTE = "The MP4 conversion failed, so the recording was kept as MKV (it plays in VLC)."


class State(Enum):
    IDLE = "idle"
    STARTING = "starting"
    RECORDING = "recording"
    SAVING = "saving"
    PREVIEWING = "previewing"


def format_clock(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def saved_message(path: str) -> str:
    message = f"Saved: {path}"
    return f"{message}\n{MKV_KEPT_NOTE}" if path.endswith(".mkv") else message


class CornerCamApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        try:
            self._setup()
        except FfmpegNotFoundError:
            super().destroy()
            raise

    def _setup(self) -> None:
        self.title(f"{APP_NAME} {__version__}")
        apply_theme(self)
        set_window_icon(self)
        self.settings = load_settings()
        self.ffmpeg = find_ffmpeg()
        self.recorder = Recorder(self.ffmpeg)
        self.hotkey = GlobalHotkey()
        self.results: queue.Queue = queue.Queue()
        self.state = State.IDLE
        self.closing = False
        self.hotkey_taken = False
        self.areas: list[ScreenArea] = []
        self.devices = DeviceLists()
        self.camera_choices: dict[str, Device] = {}
        self.mic_choices: dict[str, Device] = {}
        self.lockable: list = []
        self._build_vars()
        layout.build(self)
        self._on_layout_change()
        self._refresh_screens()
        self._fix_minimum_size()
        self.record_button.focus_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._paint_job = self.after(FIRST_PAINT_MS, self._after_first_paint)
        self._poll_job = self.after(POLL_MS, self._poll)

    def _build_vars(self) -> None:
        s = self.settings
        self.screen_var = tk.StringVar(value=s.screen)
        self.camera_var = tk.StringVar(value=s.camera or NONE_LABEL)
        self.mic_var = tk.StringVar(value=s.microphone or NONE_LABEL)
        self.corner_var = tk.StringVar(value=s.corner_enum().value)
        self.size_var = tk.IntVar(value=s.camera_percent)
        self.size_label_var = tk.StringVar()
        self.mirror_var = tk.BooleanVar(value=s.mirror_camera)
        self.minimize_var = tk.BooleanVar(value=s.minimize_on_record)
        self.fps_var = tk.IntVar(value=s.fps)
        self.height_var = tk.StringVar(value=self._height_label(s.output_height))
        self.dir_var = tk.StringVar(value=s.output_dir)
        self.status_var = tk.StringVar(value="Looking for cameras and microphones...")
        self.timer_var = tk.StringVar(value=format_clock(0))

    @staticmethod
    def _height_label(height: int) -> str:
        return next((k for k, v in layout.HEIGHT_CHOICES.items() if v == height), "Original")

    def _fix_minimum_size(self) -> None:
        """The window may be widened, never shrunk until controls are cut off."""
        self.update_idletasks()
        self.minsize(self.winfo_reqwidth(), self.winfo_reqheight())

    @property
    def state_name(self) -> str:
        return self.state.value

    def _set_state(self, state: State) -> None:
        self.state = state
        idle = state is State.IDLE
        for widget, idle_state in self.lockable:
            widget.state([idle_state, "!disabled"] if idle else ["disabled"])
        recording = state is State.RECORDING
        self.record_button.configure(text="Stop recording  (F9)" if recording else "Start recording  (F9)")
        self.record_button.state(["!disabled"] if idle or recording else ["disabled"])
        self.timer_label.configure(style="Recording.Timer.TLabel" if recording else "Timer.TLabel")

    def _run(self, task, *args) -> None:
        threading.Thread(target=lambda: self.results.put(task(*args)), daemon=True).start()

    def _after_first_paint(self) -> None:
        self.update_idletasks()
        if not os.environ.get(SHOW_IN_CAPTURE_ENV):
            exclude_window_from_capture(self.winfo_id())
        self.hotkey_taken = not self.hotkey.start() and IS_WINDOWS
        self._refresh_devices()

    def _refresh_screens(self) -> None:
        self.areas = screen_choices((self.winfo_screenwidth(), self.winfo_screenheight()))
        labels = [a.label for a in self.areas]
        self.screen_box["values"] = labels
        if self.screen_var.get() not in labels:
            self.screen_var.set(default_screen(self.areas).label)

    def _identify_screens(self) -> None:
        self._refresh_screens()
        flash_numbers(self, [area for area in self.areas if area.label.startswith("Screen ")])

    def _refresh_devices(self) -> None:
        self._refresh_screens()
        self.status_var.set("Looking for cameras and microphones...")
        self._run(tasks.scan_devices, self.ffmpeg)

    def _on_devices(self, devices: DeviceLists) -> None:
        self.devices = devices
        self.camera_choices = {device.display_name: device for device in devices.cameras}
        self.mic_choices = {device.display_name: device for device in devices.microphones}
        self.camera_box["values"] = [NONE_LABEL, *self.camera_choices]
        self.mic_box["values"] = [NONE_LABEL, *self.mic_choices]
        self._pick_default(self.camera_var, list(self.camera_choices))
        self._pick_default(self.mic_var, list(self.mic_choices))
        self.status_var.set(self._scan_summary(devices))

    def _scan_summary(self, devices: DeviceLists) -> str:
        parts = [f"Found {len(devices.cameras)} camera(s) and {len(devices.microphones)} microphone(s)."]
        if not devices.cameras or not devices.microphones:
            parts.append(NO_DEVICE_HINT)
        if self.hotkey_taken:
            parts.append(HOTKEY_TAKEN_HINT)
        return " ".join(parts)

    @staticmethod
    def _pick_default(variable: tk.StringVar, choices: list[str]) -> None:
        if variable.get() in choices:
            return
        variable.set(choices[0] if choices else NONE_LABEL)

    def _on_layout_change(self) -> None:
        self.size_label_var.set(f"{self.size_var.get()}%")
        self.preview.sketch(Corner(self.corner_var.get()), self.size_var.get())

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.dir_var.get() or None)
        if chosen:
            self.dir_var.set(chosen)

    def _output_dir(self) -> str:
        return self.dir_var.get().strip() or default_output_dir()

    def _open_folder(self) -> None:
        folder = self._output_dir()
        try:
            os.makedirs(folder, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", folder])
        except OSError as error:
            messagebox.showerror(APP_NAME, f"Could not open the folder '{folder}': {error}")

    def _current_config(self) -> RecordingConfig:
        area = next((a for a in self.areas if a.label == self.screen_var.get()), default_screen(self.areas))
        return RecordingConfig(
            area=area,
            camera=self.camera_choices.get(self.camera_var.get()),
            microphone=self.mic_choices.get(self.mic_var.get()),
            corner=Corner(self.corner_var.get()),
            camera_percent=int(self.size_var.get()),
            fps=int(self.fps_var.get()),
            output_height=layout.HEIGHT_CHOICES[self.height_var.get()],
            mirror_camera=self.mirror_var.get(),
        )

    def _save_settings(self) -> None:
        config = self._current_config()
        settings = Settings(
            camera=self.camera_var.get(), microphone=self.mic_var.get(), screen=config.area.label,
            corner=config.corner.value, camera_percent=config.camera_percent, fps=config.fps,
            output_height=config.output_height, mirror_camera=config.mirror_camera,
            minimize_on_record=self.minimize_var.get(), output_dir=self.dir_var.get(),
        )  # fmt: skip
        try:
            save_settings(settings)
        except OSError as error:
            self.status_var.set(f"Your choices could not be saved: {error}")

    def _toggle(self) -> None:
        if self.state is State.RECORDING:
            self._stop()
        elif self.state is State.IDLE and self.areas:
            self._start()

    def _start(self) -> None:
        self._set_state(State.STARTING)
        self.status_var.set("Checking camera and microphone...")
        self._save_settings()
        self.timer_var.set(format_clock(0))
        self._run(tasks.start_recording, self.ffmpeg, self.recorder, self._current_config(), self._output_dir())

    def _stop(self) -> None:
        self._set_state(State.SAVING)
        self.status_var.set("Finishing the file...")
        self._run(tasks.stop_recording, self.recorder)

    def _start_preview(self) -> None:
        if self.state is not State.IDLE or not self.areas:
            return
        self._set_state(State.PREVIEWING)
        self.status_var.set("Rendering preview...")
        self._run(tasks.make_preview, self.ffmpeg, self._current_config())

    def _poll(self) -> None:
        self._poll_job = self.after(POLL_MS, self._poll)
        self._drain_hotkey()
        if self.state is State.RECORDING:
            self._watch_recording()
        self._drain_results()

    def _watch_recording(self) -> None:
        if not self.recorder.has_died:
            self.timer_var.set(format_clock(self.recorder.elapsed_seconds))
            return
        self._set_state(State.SAVING)
        self.status_var.set("Recording stopped unexpectedly. Saving what was captured...")
        self._run(tasks.salvage_recording, self.recorder)

    def destroy(self) -> None:
        """Cancel the timers so they cannot fire into a destroyed interpreter."""
        self.after_cancel(self._paint_job)
        self.after_cancel(self._poll_job)
        super().destroy()

    def _drain_hotkey(self) -> None:
        while not self.hotkey.events.empty():
            self.hotkey.events.get_nowait()
            if not self.closing:
                self._toggle()

    def _drain_results(self) -> None:
        if self.results.empty():
            return
        kind, payload = self.results.get_nowait()
        getattr(self, f"_on_{kind}")(payload)
        if self.closing:
            self._continue_closing()

    def _on_started(self, path: str) -> None:
        self._set_state(State.RECORDING)
        self.status_var.set(f"Recording to {path}")
        if self.minimize_var.get() and not self.closing:
            self.iconify()

    def _on_saved(self, path: str) -> None:
        self._set_state(State.IDLE)
        self.deiconify()
        self.status_var.set(saved_message(path))

    def _on_interrupted(self, payload: tuple[str, str]) -> None:
        path, log = payload
        self._on_saved(path)
        cause = explain_failure(log) or "ffmpeg quit unexpectedly."
        messagebox.showerror(APP_NAME, f"Recording stopped early. {cause}\n\n{saved_message(path)}")

    def _on_failure(self) -> None:
        self._set_state(State.IDLE)
        self.deiconify()
        self.status_var.set("Something went wrong. Pick another device or None, then try again.")

    def _on_error(self, message: str) -> None:
        self._on_failure()
        messagebox.showerror(APP_NAME, message[:MESSAGE_TAIL_CHARS])

    def _on_device_error(self, payload: tuple[str, str]) -> None:
        message, capability = payload
        self._on_failure()
        kind = "camera" if capability == CAMERA else "microphone"
        question = f"{message[:MESSAGE_TAIL_CHARS]}\n\nOpen the Windows {kind} privacy settings now?"
        if messagebox.askyesno(APP_NAME, question, icon="warning"):
            open_privacy_settings(capability)

    def _on_preview(self, path: str) -> None:
        self._set_state(State.IDLE)
        self.preview.show_image(path)
        self.status_var.set("Preview shows exactly what the recording will look like.")

    def _on_close(self) -> None:
        if self.closing:
            return
        if self.state is State.RECORDING and not messagebox.askyesno(APP_NAME, "Recording is running. Stop and save it?"):
            return
        self.closing = True
        self._continue_closing()

    def _continue_closing(self) -> None:
        """Never leave ffmpeg running or a file half written: wait, stop, then close."""
        if self.state is State.RECORDING:
            self._stop()
        elif self.state is State.IDLE:
            self._close_now()
        else:
            self.status_var.set("Closing as soon as the current step finishes...")

    def _close_now(self) -> None:
        self._save_settings()
        self.hotkey.stop()
        self.destroy()


def show_startup_error(message: str) -> None:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(APP_NAME, message)
    root.destroy()


def main() -> int:
    set_dpi_aware()
    try:
        app = CornerCamApp()
    except FfmpegNotFoundError as error:
        show_startup_error(f"CornerCam cannot start: {error}. Please reinstall CornerCam.")
        return 1
    app.mainloop()
    return 0
