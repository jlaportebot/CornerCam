#!/bin/bash
# Temporary CI probe: Linux capture options on a GitHub Ubuntu runner.
set -x
F=$(python3 -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
"$F" -hide_banner -encoders 2>&1 | grep -E "264"
sudo apt-get update -qq
for pkg in ffmpeg xvfb x11-xserver-utils pulseaudio pulseaudio-utils gstreamer1.0-pipewire gstreamer1.0-tools gstreamer1.0-plugins-base \
  sway xdg-desktop-portal xdg-desktop-portal-wlr pipewire wireplumber python3-jeepney python3-tk dbus-x11; do
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$pkg" >/dev/null 2>&1 || echo "APT FAILED: $pkg"
done
ffmpeg -hide_banner -version | head -1
sudo modprobe v4l2loopback devices=1 video_nr=10 card_label="CornerCam Test Cam" exclusive_caps=1
sudo chmod 666 /dev/video10
ffmpeg -hide_banner -loglevel error -re -f lavfi -i "testsrc=s=1280x720:r=30" -t 120 -pix_fmt yuyv422 -f v4l2 /dev/video10 &
sleep 3
ffmpeg -hide_banner -sources v4l2 2>&1
ffmpeg -hide_banner -f v4l2 -list_formats all -i /dev/video10 2>&1 | tail -4
ffmpeg -hide_banner -f v4l2 -input_format mjpeg -video_size 1280x720 -framerate 30 -i /dev/video10 -frames:v 2 -f null - 2>&1 | tail -3
Xvfb :99 -screen 0 3840x1080x24 +extension RANDR >/dev/null 2>&1 &
sleep 2
export DISPLAY=:99
xrandr --listactivemonitors
xrandr --setmonitor CC-1 1920/508x1080/286+0+0 none; xrandr --setmonitor CC-2 1920/508x1080/286+1920+0 none
xrandr --listactivemonitors
pulseaudio --start --exit-idle-time=-1 2>&1; sleep 1
pactl load-module module-null-sink sink_name=cc_sink sink_properties=device.description=CornerCamSink
pactl load-module module-virtual-source source_name=cc_mic master=cc_sink.monitor source_properties=device.description=CornerCamMic
ffmpeg -hide_banner -sources pulse 2>&1
"$F" -hide_banner -sources pulse 2>&1
"$F" -hide_banner -f pulse -i cc_mic -t 1 -f null - 2>&1 | tail -2
ffmpeg -hide_banner -y -copyts -f x11grab -framerate 30 -video_size 1920x1080 -i :99 -f v4l2 -use_wallclock_as_timestamps 1 -i /dev/video10 \
  -f pulse -i cc_mic -map 0:v -map 1:v -map 2:a -c:v mjpeg -c:a pcm_s16le -t 3 sync.mkv 2>&1 | tail -2
ffmpeg -hide_banner -loglevel error -copyts -i sync.mkv -map 0 -c copy -f framecrc - 2>&1 | grep -E "^#tb|^[012]," | awk -F, '{c[$1]++; if (c[$1] <= 2) print}'
python3 -c "import tkinter; r = tkinter.Tk(); r.update(); print('tk', r.winfo_screenwidth()); r.destroy()"
# --- headless Wayland: sway + xdg-desktop-portal-wlr + pipewire
export XDG_RUNTIME_DIR=/tmp/xdg; mkdir -p -m 700 $XDG_RUNTIME_DIR
unset DISPLAY
mkdir -p ~/.config/xdg-desktop-portal-wlr ~/.config/sway ~/.config/xdg-desktop-portal
printf '[screencast]\nchooser_type=none\noutput_name=HEADLESS-1\n' > ~/.config/xdg-desktop-portal-wlr/config
printf '[preferred]\ndefault=wlr\n' > ~/.config/xdg-desktop-portal/sway-portals.conf
printf 'output HEADLESS-1 resolution 1280x720\nexec dbus-update-activation-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP\n' > ~/.config/sway/config
cat > /tmp/wl.sh <<'EOF'
set -x
export XDG_CURRENT_DESKTOP=sway
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman sway -d > /tmp/sway.log 2>&1 &
sleep 3
export WAYLAND_DISPLAY=$(ls $XDG_RUNTIME_DIR | grep -m1 '^wayland-[0-9]*$')
echo "WAYLAND_DISPLAY=$WAYLAND_DISPLAY"
pipewire > /tmp/pw.log 2>&1 & sleep 1; wireplumber > /tmp/wp.log 2>&1 & sleep 2
/usr/libexec/xdg-desktop-portal-wlr -l DEBUG > /tmp/xdpw.log 2>&1 &
sleep 1
/usr/libexec/xdg-desktop-portal -v > /tmp/xdp.log 2>&1 &
sleep 3
busctl --user get-property org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop org.freedesktop.portal.ScreenCast AvailableSourceTypes
python3 ci-probe/portal_proto.py /tmp/wl.mp4 2>&1 | tail -8
ffmpeg -hide_banner -i /tmp/wl.mp4 2>&1 | grep -E "Stream|Duration"
tail -5 /tmp/sway.log /tmp/xdpw.log /tmp/xdp.log
EOF
dbus-run-session -- bash /tmp/wl.sh
