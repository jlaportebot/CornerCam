## CornerCam 1.1.0

### Fixed
- **Cameras and microphones were not detected.** The bundled ffmpeg (9.x) labels its device
  list differently from older versions, and CornerCam read none of it. Detection now handles
  every ffmpeg format and was verified against real output from a Windows machine.
- **Devices that are listed but cannot be opened** (camera busy in Teams/Zoom, or Windows
  privacy switches turned off) now give a clear message and a button that opens the right
  Windows privacy page, instead of a failed recording.
- **Microphones that reject the default audio format** now fall back to a format the
  driver says it supports.

### Multiple monitors
- Every monitor is listed as `Screen N - WIDTHxHEIGHT (primary / left of primary / ...)`,
  plus **All screens**. The primary monitor is selected by default.
- **Identify screens** flashes each screen's number on that screen.
- Recording a monitor captures exactly that monitor, including on scaled displays
  (125%, 150%, ...) and setups where screens sit left of or above the primary
  (the bundled ffmpeg is now per-monitor DPI aware).

### Downloads
- **CornerCam-Setup-1.1.0.exe**: one-click installer (no admin rights needed).
- **CornerCam.exe**: portable, no install.

Troubleshooting: `CornerCam.exe --self-test report.json` writes what was detected and the
result of a 3-second test recording.
