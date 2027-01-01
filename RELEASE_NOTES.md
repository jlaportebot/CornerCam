## CornerCam 1.2.0

For Windows 10 and 11 (64-bit).

### Fixed
- A recording that stops by itself (ffmpeg quits, disk full, device lost) is now noticed:
  CornerCam saves what was captured and says why, instead of showing a running timer.
- A "Save to" folder that cannot be created no longer leaves the window stuck.
- Closing the window while a recording is starting or being saved now waits, stops and
  saves first, so no ffmpeg process or half-written file is left behind.
- If the MP4 conversion fails, the unfinished MP4 is removed and you are told the MKV was kept.
- The MKV is written to disk continuously, so a crash keeps the take.
- A damaged settings file, a missing ffmpeg and a taken F9 key now give clear messages
  or safe defaults instead of failing silently.
- Rendering a preview can no longer collide with starting a recording.

### Interface
- Aligned sections, a size percentage, controls locked while recording, a red timer,
  Tab and Enter keyboard use, high-DPI scaling, and a window you can widen.
- The preview frame is shown whole.

### Downloads
- **CornerCam-Setup-1.2.0.exe**: installer (no admin rights needed).
- **CornerCam.exe**: portable, no install.

The apps are not code signed, so Windows SmartScreen may warn: choose **More info**, then
**Run anyway**. They include FFmpeg under the GPL; see `THIRD_PARTY_NOTICES.md`.
