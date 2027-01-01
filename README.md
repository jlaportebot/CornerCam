# CornerCam

**Record your screen, your microphone and your face in a corner, as one MP4.
Free, no watermark, no subscription.**

**Windows 10 and 11 only (64-bit).**

![The CornerCam window](docs/screenshot.png)

[![CI](https://github.com/jlaportebot/CornerCam/actions/workflows/ci.yml/badge.svg)](https://github.com/jlaportebot/CornerCam/actions/workflows/ci.yml)
[![Windows build](https://github.com/jlaportebot/CornerCam/actions/workflows/build-windows.yml/badge.svg)](https://github.com/jlaportebot/CornerCam/actions/workflows/build-windows.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-c8f560.svg)](LICENSE)

## Install (one click)

Download **`CornerCam-Setup-<version>.exe`** from the
[Releases page](https://github.com/jlaportebot/CornerCam/releases/latest) and run it.
No admin rights, no Python, nothing else to install (ffmpeg is bundled). It adds a Start
menu entry and a desktop shortcut. A portable `CornerCam.exe` is on the same page.

The downloads are **not code signed**, so Windows SmartScreen may warn about an unrecognised app:
choose **More info**, then **Run anyway**. Building it yourself from this repository is also an option.

## Use it

1. Pick the **screen**, **camera** and **microphone**. With several monitors each one is listed
   with its size and position (`Screen 2 - 2560x1440 (right of primary)`), plus **All screens**;
   **Identify screens** flashes each number on its monitor.
2. Choose which **corner** the face cam sits in, and how big it is. **Preview frame** renders
   exactly what the recording will look like.
3. Press **Start recording** (or **F9** from any app). The window minimizes out of the way.
4. Press **F9** again, or restore the window and press **Stop**. The MP4 is saved to
   `Videos\CornerCam` (changeable).

If something interrupts a recording (a full disk, a lost device), CornerCam saves what it has and
tells you why. If the final MP4 conversion fails, the MKV is kept.

Camera and microphone are both optional: choose **None** for a screen-only recording.

### Camera or microphone missing / won't open

- Close apps that may hold the camera (Teams, Zoom, the Camera app) and press **Refresh devices**.
- Windows **Settings > Privacy & security > Camera / Microphone**: turn on access and
  **Let desktop apps access your camera / microphone**. CornerCam detects when these are off
  and offers to open the page.
- `CornerCam.exe --self-test report.json` writes everything CornerCam detected plus the result of a
  3-second test recording; the raw device scan is also saved to `%APPDATA%\CornerCam\device-scan.log`.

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
decode the output to prove the camera lands in each corner. On Windows, CI installs a virtual
webcam, a real WDM microphone driver (VB-CABLE) and a second monitor (Virtual Display Driver),
then checks the app window lists the devices, records camera + mic + screen, and covers each
monitor in a different colour to prove each screen choice records exactly that monitor. The
built `.exe` runs `--self-test` against the same devices before it is packaged.

CI also saves a screenshot and a short sample recording made by the built app (artifact `demo-media`).

Build the installer on Windows: `tools/fetch_ffmpeg.ps1`, set `CORNERCAM_FFMPEG_EXE`,
`pyinstaller --clean --noconfirm CornerCam.spec`, then Inno Setup on `installer/CornerCam.iss`.
Push a `v*` tag and CI publishes the installer and portable exe to a release.

## License

CornerCam is [MIT](LICENSE). The bundled FFmpeg is GPL; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
