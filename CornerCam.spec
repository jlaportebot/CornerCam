# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: one-file, windowed CornerCam.exe with ffmpeg bundled.

Build with:
    set CORNERCAM_FFMPEG_EXE=path\to\ffmpeg.exe   (CI downloads it)
    pyinstaller --clean --noconfirm CornerCam.spec
"""

import os
import sys

PROJECT_ROOT = os.path.abspath(os.getcwd())
sys.path.insert(0, PROJECT_ROOT)

IS_WINDOWS = sys.platform == "win32"
FFMPEG_EXE = os.environ.get("CORNERCAM_FFMPEG_EXE", "")
ICON = os.path.join(PROJECT_ROOT, "assets", "cornercam.ico")
VERSION = os.path.join(PROJECT_ROOT, "version_info.txt")

if not (FFMPEG_EXE and os.path.isfile(FFMPEG_EXE)):
    raise SystemExit("Set CORNERCAM_FFMPEG_EXE to an ffmpeg.exe with gdigrab, dshow and libx264")

a = Analysis(
    ["main.pyw"],
    pathex=[PROJECT_ROOT],
    binaries=[(FFMPEG_EXE, ".")],
    datas=[
        (ICON, "assets"),
        (os.path.join(PROJECT_ROOT, "LICENSE"), "."),
        (os.path.join(PROJECT_ROOT, "THIRD_PARTY_NOTICES.md"), "."),
        (os.path.join(PROJECT_ROOT, "licenses", "GPL-3.0.txt"), "licenses"),
    ],
    hiddenimports=[],
    excludes=["matplotlib", "numpy", "pandas", "PIL", "PyQt5", "PySide2", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="CornerCam",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON if IS_WINDOWS else None,
    version=VERSION if IS_WINDOWS else None,
)
