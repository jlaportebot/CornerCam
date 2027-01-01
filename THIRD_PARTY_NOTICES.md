# Third-party notices

CornerCam's own source code is MIT licensed (see `LICENSE`). The Windows downloads
(`CornerCam.exe` and the installer) also contain the software below under its own terms.

## FFmpeg

| | |
|---|---|
| Build | `9.0.2-essentials_build-www.gyan.dev` (Windows x86_64, static) |
| Obtained from | the `imageio-ffmpeg` 0.8.2 wheel on PyPI (see `tools/fetch_ffmpeg.ps1`) |
| Licence | GNU General Public License, version 3 or later (built with `--enable-gpl --enable-version3`, including libx264 and libx265). Full text: `licenses/GPL-3.0.txt` |
| Change made by CornerCam | a per-monitor DPI-aware application manifest is embedded (`tools/ffmpeg-dpi.manifest`, applied by `tools/embed_dpi_manifest.ps1`). No code is changed. |

CornerCam runs FFmpeg as a separate program; it does not link against it.

### Source code

* FFmpeg 9.0.2: <https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz>
* The build, and the versions of the libraries compiled into it:
  <https://www.gyan.dev/ffmpeg/builds/> and <https://github.com/GyanD/codexffmpeg/releases/tag/9.0.2>
* x264: <https://code.videolan.org/videolan/x264>

`ffmpeg.exe -version` and `ffmpeg.exe -buildconf` report the exact configuration.
FFmpeg is a trademark of Fabrice Bellard. CornerCam is not affiliated with the FFmpeg project.

## Python, Tcl/Tk and PyInstaller

The executable bundles CPython ([PSF licence](https://docs.python.org/3/license.html)),
Tcl/Tk ([BSD-style licence](https://www.tcl.tk/software/tcltk/license.html)) and the
PyInstaller bootloader ([GPL with an exception that allows any licence for the bundled app](https://pyinstaller.org/en/stable/license.html)).
