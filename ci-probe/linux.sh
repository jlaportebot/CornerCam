#!/bin/bash
# Temporary CI probe: Linux capture options on a GitHub Ubuntu runner.
set -x
lsb_release -a 2>/dev/null; uname -r
F=$(python3 -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
"$F" -hide_banner -version | head -1
"$F" -hide_banner -devices 2>&1 | tail -n +5
sudo apt-get update -qq
sudo apt-get install -y -qq ffmpeg xvfb pulseaudio-utils pipewire pipewire-pulse wireplumber v4l2loopback-utils \
  "linux-modules-extra-$(uname -r)" gstreamer1.0-pipewire gstreamer1.0-tools sway xdg-desktop-portal xdg-desktop-portal-wlr \
  python3-jeepney dbus-user-session x11-xserver-utils >/dev/null 2>&1
ffmpeg -hide_banner -version | head -1
ffmpeg -hide_banner -h full 2>&1 | grep -E "^\s*-isync|^\s*-fps_mode" | head -2
sudo modprobe v4l2loopback devices=1 video_nr=10 card_label="CornerCam Test Cam" exclusive_caps=1; echo "modprobe $?"
ls -la /dev/video* 2>&1
ffmpeg -hide_banner -re -f lavfi -i "testsrc=s=640x480:r=30" -t 30 -pix_fmt yuyv422 -f v4l2 /dev/video10 >/dev/null 2>&1 &
sleep 2
ffmpeg -hide_banner -sources v4l2 2>&1
ffmpeg -hide_banner -f v4l2 -list_formats all -i /dev/video10 2>&1 | tail -4
for d in /sys/class/video4linux/*; do echo "$d $(cat $d/name)"; readlink -f $d/device; done
ffmpeg -hide_banner -f v4l2 -input_format mjpeg -video_size 1280x720 -framerate 30 -i /dev/video10 -frames:v 2 -f null - 2>&1 | tail -3
Xvfb :99 -screen 0 1920x1080x24 +extension RANDR >/dev/null 2>&1 &
sleep 2
DISPLAY=:99 xrandr --listactivemonitors
pulseaudio --start --exit-idle-time=-1 2>&1 || true
pactl load-module module-null-sink sink_name=cc_sink 2>&1
pactl load-module module-virtual-source source_name=cc_mic master=cc_sink.monitor 2>&1
ffmpeg -hide_banner -sources pulse 2>&1
pactl list short sources
"$F" -hide_banner -sources pulse 2>&1 | head -5
"$F" -hide_banner -f x11grab -video_size 320x240 -i :99 -frames:v 1 -f null - 2>&1 | tail -2
ffmpeg -hide_banner -y -copyts -f x11grab -framerate 30 -video_size 1920x1080 -i :99 -f v4l2 -use_wallclock_as_timestamps 1 -i /dev/video10 \
  -f pulse -i cc_mic -map 0:v -map 1:v -map 2:a -c:v mjpeg -c:a pcm_s16le -t 3 sync.mkv 2>&1 | tail -3
ffmpeg -hide_banner -loglevel error -copyts -i sync.mkv -map 0 -c copy -f framecrc - 2>&1 | grep -E "^#tb|^[012]," | awk -F, '{c[$1]++; if (c[$1] <= 2) print}'
