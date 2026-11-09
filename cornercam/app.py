"""Entry point: `--smoke-test` checks the frozen build, otherwise opens the window."""

from __future__ import annotations

import sys

SMOKE_FLAG = "--smoke-test"


def smoke_test() -> int:
    from .ffmpeg_locator import capture_features, find_ffmpeg

    features = capture_features(find_ffmpeg())
    missing = [name for name, present in features.items() if not present]
    if sys.platform == "win32" and missing:
        return 2
    import tkinter

    root = tkinter.Tk()
    root.update_idletasks()
    root.destroy()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if SMOKE_FLAG in args:
        return smoke_test()
    from .gui import main as run_gui

    return run_gui()
