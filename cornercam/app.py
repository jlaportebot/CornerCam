"""Entry point.

CornerCam.exe                      open the window
CornerCam.exe --smoke-test         check the frozen build can start (CI)
CornerCam.exe --self-test FILE     detect screens/cameras/mics, record a few seconds
                                   with the first of each, write a JSON report to FILE
"""

from __future__ import annotations

import sys

SMOKE_FLAG = "--smoke-test"
SELF_TEST_FLAG = "--self-test"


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
    if SELF_TEST_FLAG in args:
        from .selftest import run_self_test

        index = args.index(SELF_TEST_FLAG)
        return run_self_test(args[index + 1] if index + 1 < len(args) else "cornercam-self-test.json")
    from .gui import main as run_gui

    return run_gui()
