"""Colours and ttk styling."""

from __future__ import annotations

from tkinter import ttk

BG = "#14161a"
PANEL = "#1d2026"
FG = "#e8eaed"
MUTED = "#8b93a0"
ACCENT = "#ff4d4d"
ACCENT_ACTIVE = "#ff7070"
FIELD = "#262a31"


def apply_theme(root) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=BG)
    style.configure(".", background=BG, foreground=FG, fieldbackground=FIELD, bordercolor=PANEL)
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
    style.configure("Timer.TLabel", font=("Consolas", 22, "bold"))
    style.configure("TFrame", background=BG)
    style.configure("TLabelframe", background=BG, bordercolor=PANEL)
    style.configure("TLabelframe.Label", background=BG, foreground=MUTED)
    style.configure("TCheckbutton", background=BG, foreground=FG)
    style.configure("TRadiobutton", background=BG, foreground=FG)
    style.configure("TButton", background=PANEL, foreground=FG, padding=6)
    style.map("TButton", background=[("active", FIELD)])
    style.configure("Record.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 13, "bold"), padding=10)
    style.map("Record.TButton", background=[("active", ACCENT_ACTIVE)])
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)])
