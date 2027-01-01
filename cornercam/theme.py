"""Colours, spacing and ttk styling."""

from __future__ import annotations

from tkinter import ttk

BG = "#14161a"
PANEL = "#1d2026"
FG = "#e8eaed"
MUTED = "#8b93a0"
DISABLED = "#5b626d"
ACCENT = "#ff4d4d"
ACCENT_ACTIVE = "#ff7070"
ACCENT_DISABLED = "#7a3438"
FIELD = "#262a31"

BASE_DPI = 96
PAD = 12
GAP = 6
FRAME_PAD = 8
LABEL_COLUMN = 90


def px(widget, pixels: int) -> int:
    """Scale a 96 dpi pixel size to the screen's DPI (fonts already scale by themselves)."""
    return round(pixels * widget.winfo_fpixels("1i") / BASE_DPI)


def apply_theme(root) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=BG)
    style.configure(
        ".",
        background=BG,
        foreground=FG,
        fieldbackground=FIELD,
        bordercolor=FIELD,
        lightcolor=PANEL,
        darkcolor=PANEL,
        focuscolor=FG,
        troughcolor=FIELD,
    )
    style.configure("TCombobox", arrowcolor=FG)
    style.configure("Horizontal.TScale", background=MUTED)
    style.map(".", foreground=[("disabled", DISABLED)])
    _style_labels(style)
    _style_controls(style)
    # Tab moves between controls; make Enter press the focused button, as Windows users expect.
    root.bind_class("TButton", "<Return>", lambda event: event.widget.invoke())


def _style_labels(style: ttk.Style) -> None:
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
    style.configure("Timer.TLabel", font=("Consolas", 22, "bold"))
    style.configure("Recording.Timer.TLabel", foreground=ACCENT)


def _style_controls(style: ttk.Style) -> None:
    style.configure("TFrame", background=BG)
    style.configure("TLabelframe", background=BG)
    style.configure("TLabelframe.Label", background=BG, foreground=MUTED)
    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(name, background=BG, foreground=FG)
        style.map(name, background=[("active", FIELD)])
    style.configure("TButton", background=PANEL, foreground=FG, padding=6)
    style.map("TButton", background=[("disabled", BG), ("active", FIELD)])
    style.configure("Record.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 13, "bold"), padding=10)
    style.map(
        "Record.TButton",
        background=[("disabled", ACCENT_DISABLED), ("active", ACCENT_ACTIVE)],
        foreground=[("disabled", MUTED)],
    )
    for name in ("TCombobox", "TEntry"):
        style.map(name, fieldbackground=[("disabled", BG), ("readonly", FIELD)], foreground=[("disabled", DISABLED), ("readonly", FG)])
