# CornerCam

**Record your screen, your microphone and your face in a corner, as one MP4.
Free, no watermark, no subscription.**

![CornerCam icon](assets/cornercam.png)

[![CI](https://github.com/jlaportebot/CornerCam/actions/workflows/ci.yml/badge.svg)](https://github.com/jlaportebot/CornerCam/actions/workflows/ci.yml)
[![Windows build](https://github.com/jlaportebot/CornerCam/actions/workflows/build-windows.yml/badge.svg)](https://github.com/jlaportebot/CornerCam/actions/workflows/build-windows.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-c8f560.svg)](LICENSE)

## Install (one click)

Download **`CornerCam-Setup-<version>.exe`** from the
[Releases page](https://github.com/jlaportebot/CornerCam/releases/latest) and run it.
No admin rights, no Python, nothing else to install (ffmpeg is bundled). It adds a Start
menu entry and a desktop shortcut. A portable `CornerCam.exe` is on the same page.

SmartScreen may warn about an unrecognised app: choose **More info, then Run anyway**.

## Use it

1. Pick the **screen** (all screens or a single monitor), **camera** and **microphone**.
2. Choose which **corner** the face cam sits in, and how big it is. **Preview frame** renders
   exactly what the recording will look like.
3. Press **Start recording** (or **F9** from any app). The window minimizes out of the way.
4. Press **F9** again, or restore the window and press **Stop**. The MP4 is saved to
   `Videos\CornerCam` (changeable).

Camera and microphone are both optional: choose **None** for a screen-only recording.

## How it works

CornerCam drives one bundled ffmpeg process: `gdigrab` captures the screen (with the mouse
cursor), `dshow` captures the camera and microphone, an `overlay` filter pins the
camera to the corner, and `libx264` + AAC encode it. It records to MKV first, so a crash
never loses the whole take, then remuxes to a fast-start MP4 when you stop.

## Develop

```
python -m unittest discover -s tests -t . -v   # needs ffmpeg on PATH
ruff check . && ruff format --check .
python main.pyw
```

The tests run real ffmpeg with synthetic sources (a red "camera" over a blue "screen") and
decode the output to prove the camera lands in each corner. On Windows, CI also records the
real desktop through gdigrab.

Build the installer on Windows: `tools/fetch_ffmpeg.ps1`, set `CORNERCAM_FFMPEG_EXE`,
`pyinstaller --clean --noconfirm CornerCam.spec`, then Inno Setup on `installer/CornerCam.iss`.
Push a `v*` tag and CI publishes the installer and portable exe to a release.

## License

MIT. The bundled ffmpeg build is GPL (it includes libx264).
