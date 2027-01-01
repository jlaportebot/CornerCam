"""Builds the window's widgets and wires them to the app's variables and actions."""

from __future__ import annotations

from tkinter import ttk

from . import APP_NAME
from .model import Corner
from .preview_pane import PreviewPane
from .theme import FRAME_PAD, GAP, LABEL_COLUMN, PAD, px

FPS_CHOICES = (24, 30, 60)
HEIGHT_CHOICES = {"Original": 0, "1080p": 1080, "720p": 720}
SIZE_RANGE = (10, 40)
SCALE_LENGTH = 130
STATUS_WRAP = 500
CORNER_LABELS = {
    Corner.TOP_LEFT: "Top left",
    Corner.TOP_RIGHT: "Top right",
    Corner.BOTTOM_LEFT: "Bottom left",
    Corner.BOTTOM_RIGHT: "Bottom right",
}


def build(app) -> None:
    """Create every widget. Creation order is the keyboard (Tab) order."""
    app.columnconfigure(0, weight=1)
    body = ttk.Frame(app, padding=px(app, PAD))
    body.grid(sticky="nsew")
    body.columnconfigure(0, weight=1)
    _heading(body).grid(row=0, column=0, sticky="w")
    for row, builder in enumerate((_sources, _camera, _output), start=1):
        builder(app, body).grid(row=row, column=0, sticky="ew", pady=(px(app, GAP), 0))
    _record_row(app, body).grid(row=4, column=0, sticky="ew", pady=(px(app, PAD), 0))
    status = ttk.Label(body, textvariable=app.status_var, style="Muted.TLabel", wraplength=px(app, STATUS_WRAP))
    status.grid(row=5, column=0, sticky="w", pady=(px(app, GAP), 0))


def _heading(parent) -> ttk.Frame:
    row = ttk.Frame(parent)
    ttk.Label(row, text=APP_NAME, style="Title.TLabel").pack(side="left", anchor="s")
    ttk.Label(row, text="   Screen + face cam + mic, saved as MP4", style="Muted.TLabel").pack(side="left", anchor="s")
    return row


def _section(app, parent, title: str) -> ttk.LabelFrame:
    """A titled box whose label column lines up with the other boxes."""
    frame = ttk.LabelFrame(parent, text=title, padding=px(app, FRAME_PAD))
    frame.columnconfigure(0, minsize=px(app, LABEL_COLUMN))
    frame.columnconfigure(1, weight=1)
    return frame


def _label(app, frame, text: str, row: int) -> None:
    ttk.Label(frame, text=text).grid(row=row, column=0, sticky="w", pady=px(app, 2))


def _lockable(app, widget, idle_state: str = "!disabled"):
    """Register a control that must not change while recording."""
    app.lockable.append((widget, idle_state))
    return widget


def _combo(app, frame, label: str, variable, row: int) -> ttk.Combobox:
    _label(app, frame, label, row)
    box = _lockable(app, ttk.Combobox(frame, textvariable=variable, state="readonly", width=44), "readonly")
    box.grid(row=row, column=1, sticky="ew", pady=px(app, 2))
    return box


def _sources(app, parent) -> ttk.LabelFrame:
    frame = _section(app, parent, "Sources")
    app.screen_box = _combo(app, frame, "Screen", app.screen_var, 0)
    app.camera_box = _combo(app, frame, "Camera", app.camera_var, 1)
    app.mic_box = _combo(app, frame, "Microphone", app.mic_var, 2)
    buttons = ttk.Frame(frame)
    buttons.grid(row=3, column=1, sticky="e", pady=(px(app, GAP), 0))
    identify = ttk.Button(buttons, text="Identify screens", command=app._identify_screens)
    refresh = ttk.Button(buttons, text="Refresh devices", command=app._refresh_devices)
    _lockable(app, identify).grid(row=0, column=0, padx=(0, px(app, GAP)))
    _lockable(app, refresh).grid(row=0, column=1)
    return frame


def _camera(app, parent) -> ttk.LabelFrame:
    frame = _section(app, parent, "Face cam")
    _label(app, frame, "Corner", 0)
    _corner_buttons(app, frame).grid(row=0, column=1, sticky="w")
    _label(app, frame, "Size", 1)
    _size_slider(app, frame).grid(row=1, column=1, sticky="w")
    mirror = ttk.Checkbutton(frame, text="Mirror", variable=app.mirror_var)
    _lockable(app, mirror).grid(row=2, column=1, sticky="w")
    app.preview = PreviewPane(frame)
    app.preview.grid(row=0, column=2, rowspan=3, sticky="e", padx=(px(app, GAP), 0))
    button = ttk.Button(frame, text="Preview frame", command=app._start_preview)
    _lockable(app, button).grid(row=3, column=2, pady=(px(app, GAP), 0))
    return frame


def _corner_buttons(app, parent) -> ttk.Frame:
    corners = ttk.Frame(parent)
    for index, corner in enumerate(Corner):
        button = ttk.Radiobutton(
            corners, text=CORNER_LABELS[corner], value=corner.value, variable=app.corner_var, command=app._on_layout_change
        )
        _lockable(app, button).grid(row=index // 2, column=index % 2, sticky="w", padx=(0, px(app, GAP)))
    return corners


def _size_slider(app, parent) -> ttk.Frame:
    sizing = ttk.Frame(parent)
    slider = ttk.Scale(
        sizing, from_=SIZE_RANGE[0], to=SIZE_RANGE[1], variable=app.size_var,
        length=px(app, SCALE_LENGTH), command=lambda _value: app._on_layout_change(),
    )  # fmt: skip
    _lockable(app, slider).grid(row=0, column=0)
    ttk.Label(sizing, textvariable=app.size_label_var, style="Muted.TLabel", width=5).grid(row=0, column=1, padx=(px(app, GAP), 0))
    return sizing


def _output(app, parent) -> ttk.LabelFrame:
    frame = _section(app, parent, "Output")
    _label(app, frame, "Quality", 0)
    _quality(app, frame).grid(row=0, column=1, sticky="w")
    _label(app, frame, "Save to", 1)
    folder = ttk.Frame(frame)
    folder.grid(row=1, column=1, sticky="ew", pady=px(app, 2))
    folder.columnconfigure(0, weight=1)
    _lockable(app, ttk.Entry(folder, textvariable=app.dir_var)).grid(row=0, column=0, sticky="ew")
    browse = ttk.Button(folder, text="Browse", command=app._browse)
    _lockable(app, browse).grid(row=0, column=1, padx=(px(app, GAP), 0))
    minimize = ttk.Checkbutton(frame, text="Minimize while recording (F9 stops)", variable=app.minimize_var)
    _lockable(app, minimize).grid(row=2, column=1, sticky="w", pady=(px(app, 2), 0))
    return frame


def _quality(app, parent) -> ttk.Frame:
    row = ttk.Frame(parent)
    height = ttk.Combobox(row, textvariable=app.height_var, values=list(HEIGHT_CHOICES), state="readonly", width=9)
    fps = ttk.Combobox(row, textvariable=app.fps_var, values=list(FPS_CHOICES), state="readonly", width=5)
    _lockable(app, height, "readonly").grid(row=0, column=0)
    _lockable(app, fps, "readonly").grid(row=0, column=1, padx=px(app, GAP))
    ttk.Label(row, text="fps", style="Muted.TLabel").grid(row=0, column=2)
    return row


def _record_row(app, parent) -> ttk.Frame:
    row = ttk.Frame(parent)
    row.columnconfigure(2, weight=1)
    app.record_button = ttk.Button(row, text="Start recording  (F9)", style="Record.TButton", width=22, command=app._toggle)
    app.record_button.grid(row=0, column=0, sticky="w")
    app.timer_label = ttk.Label(row, textvariable=app.timer_var, style="Timer.TLabel")
    app.timer_label.grid(row=0, column=1, padx=px(app, PAD))
    ttk.Button(row, text="Open folder", command=app._open_folder).grid(row=0, column=2, sticky="e")
    return row
