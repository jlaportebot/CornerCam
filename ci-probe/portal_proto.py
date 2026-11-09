"""Prototype: xdg-desktop-portal ScreenCast -> PipeWire fd -> gst -> ffmpeg."""
import os
import secrets
import subprocess
import sys
import time

from jeepney import DBusAddress, HeaderFields, MessageType, new_method_call
from jeepney.bus_messages import MatchRule, message_bus
from jeepney.io.blocking import open_dbus_connection

PORTAL = DBusAddress("/org/freedesktop/portal/desktop", bus_name="org.freedesktop.portal.Desktop",
                     interface="org.freedesktop.portal.ScreenCast")

conn = open_dbus_connection(bus="SESSION", enable_fds=True)
sender = conn.unique_name[1:].replace(".", "_")


def request(method, signature, *args, options):
    token = "cc" + secrets.token_hex(6)
    path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    rule = MatchRule(type="signal", interface="org.freedesktop.portal.Request", member="Response", path=path)
    conn.send_and_get_reply(message_bus.AddMatch(rule))
    options = dict(options, handle_token=("s", token))
    with conn.filter(rule) as queue:
        reply = conn.send_and_get_reply(new_method_call(PORTAL, method, signature + "a{sv}", (*args, options)))
        if reply.header.message_type == MessageType.error:
            raise RuntimeError(reply.body)
        response = conn.recv_until_filtered(queue, timeout=20)
    code, results = response.body
    print(method, "->", code, {k: v for k, v in results.items()})
    return code, results


code, res = request("CreateSession", "", options={"session_handle_token": ("s", "ccsess")})
session = res["session_handle"][1]
request("SelectSources", "o", session, options={"types": ("u", 1), "cursor_mode": ("u", 2), "multiple": ("b", False)})
code, res = request("Start", "os", session, "", options={})
streams = res["streams"][1]
node, props = streams[0]
print("node", node, props)
reply = conn.send_and_get_reply(new_method_call(PORTAL, "OpenPipeWireRemote", "oa{sv}", (session, {})))
fd = reply.body[0]
raw_fd = fd.to_raw_fd()
print("pipewire fd", raw_fd)
w, h = props.get("size", ("(ii)", (0, 0)))[1]
print("size", w, h)
read_end, write_end = os.pipe()
gst = subprocess.Popen(["gst-launch-1.0", "-q", "pipewiresrc", f"fd={raw_fd}", f"path={node}", "keepalive-time=33", "do-timestamp=true",
                        "!", "videorate", "!", "video/x-raw,framerate=30/1", "!", "videoconvert", "!", "videoscale", "!",
                        f"video/x-raw,format=BGRx,width={w},height={h}", "!", "fdsink", f"fd={write_end}"],
                       pass_fds=(raw_fd, write_end))
os.close(write_end)
out = sys.argv[1]
ff = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "info", "-y", "-use_wallclock_as_timestamps", "1", "-f", "rawvideo",
                     "-pix_fmt", "bgr0", "-video_size", f"{w}x{h}", "-framerate", "30", "-i", f"pipe:{read_end}", "-t", "4",
                     "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out], pass_fds=(read_end,),
                    capture_output=True, text=True)
print(ff.stderr[-900:])
gst.terminate()
gst.wait()
