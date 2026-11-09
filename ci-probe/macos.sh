#!/bin/bash
# Temporary CI probe: what a GitHub macOS runner offers for avfoundation capture.
set -x
F=$(python3 -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
sw_vers; uname -m
"$F" -hide_banner -version | head -1
"$F" -hide_banner -devices 2>&1 | grep -iE "avfoundation"
"$F" -hide_banner -encoders 2>&1 | grep -E "videotoolbox|aac_at|libx264"
"$F" -hide_banner -h full 2>&1 | grep -E "^\s*-isync|^\s*-fps_mode" | head -2
"$F" -hide_banner -f avfoundation -list_devices true -i "" 2>&1
for db in "/Library/Application Support/com.apple.TCC/TCC.db" "$HOME/Library/Application Support/com.apple.TCC/TCC.db"; do
  echo "== $db"; sudo sqlite3 "$db" "select service, client, auth_value from access" 2>&1 | grep -iE "Screen|Camera|Microphone|ListenEvent" | head -30
done
python3 - <<'EOF'
import ctypes
cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
print("CGPreflightScreenCaptureAccess", cg.CGPreflightScreenCaptureAccess())
count = ctypes.c_uint32()
ids = (ctypes.c_uint32 * 8)()
cg.CGGetActiveDisplayList(8, ids, ctypes.byref(count))
cg.CGDisplayCopyDisplayMode.restype = ctypes.c_void_p
cg.CGDisplayModeGetPixelWidth.argtypes = [ctypes.c_void_p]
cg.CGDisplayModeGetPixelHeight.argtypes = [ctypes.c_void_p]
cg.CGDisplayModeGetPixelWidth.restype = ctypes.c_size_t
cg.CGDisplayModeGetPixelHeight.restype = ctypes.c_size_t
class P(ctypes.Structure): _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]
class S(ctypes.Structure): _fields_ = [("w", ctypes.c_double), ("h", ctypes.c_double)]
class R(ctypes.Structure): _fields_ = [("origin", P), ("size", S)]
cg.CGDisplayBounds.restype = R
cg.CGMainDisplayID.restype = ctypes.c_uint32
for i in range(count.value):
    mode = cg.CGDisplayCopyDisplayMode(ids[i])
    b = cg.CGDisplayBounds(ids[i])
    print("display", ids[i], "main", ids[i] == cg.CGMainDisplayID(), "bounds", b.origin.x, b.origin.y, b.size.w, b.size.h,
          "pixels", cg.CGDisplayModeGetPixelWidth(mode), cg.CGDisplayModeGetPixelHeight(mode))
import tkinter
root = tkinter.Tk(); root.update(); print("tk ok", root.winfo_screenwidth(), root.winfo_screenheight(), tkinter.TkVersion); root.destroy()
EOF
"$F" -hide_banner -y -f avfoundation -framerate 30 -capture_cursor 1 -i "Capture screen 0:none" -t 3 screen.mkv 2>&1 | tail -15
"$F" -hide_banner -i screen.mkv 2>&1 | grep -E "Stream|Duration"
"$F" -v error -i screen.mkv -vf "scale=4:4,format=rgb24" -frames:v 3 -f rawvideo - | xxd | head -3
"$F" -hide_banner -y -f avfoundation -framerate 30 -i "Capture screen 0:none" -t 3 -vf "showinfo" -f null - 2>&1 | grep -c pts_time
"$F" -hide_banner -f avfoundation -video_size 1x1 -framerate 1000 -i "0:none" -frames:v 1 -f null - 2>&1 | tail -12
"$F" -hide_banner -f lavfi -i testsrc=s=1920x1080:r=30 -t 2 -c:v h264_videotoolbox -b:v 8M -f null - 2>&1 | tail -3; echo "vt exit $?"
"$F" -hide_banner -y -f avfoundation -i ":0" -t 1 mic.wav 2>&1 | tail -5
brew install --cask blackhole-2ch 2>&1 | tail -2; sudo killall coreaudiod; sleep 3
"$F" -hide_banner -f avfoundation -list_devices true -i "" 2>&1 | sed -n '/audio devices/,$p'
"$F" -hide_banner -y -f avfoundation -i ":BlackHole 2ch" -t 1 mic.wav 2>&1 | tail -5; ls -la mic.wav
