"""CI: assert the frozen exe's --self-test report proves detection and recording work."""

import json
import subprocess
import sys

report_path, ffmpeg, expected_monitors = sys.argv[1], sys.argv[2], int(sys.argv[3])
with open(report_path, encoding="utf-8") as handle:
    report = json.load(handle)

print(json.dumps({k: v for k, v in report.items() if k != "raw_device_listing"}, indent=2))
problems = []
if not report["cameras"]:
    problems.append("no cameras detected")
if not report["microphones"]:
    problems.append("no microphones detected")
monitors = [s for s in report["screens"] if s["label"].startswith("Screen ")]
if len(monitors) != expected_monitors or report["windows_monitor_count"] != expected_monitors:
    problems.append(f"expected {expected_monitors} monitors, got {len(monitors)} (Windows says {report['windows_monitor_count']})")
if report["ffmpeg_dpi_awareness"] != 2:
    problems.append(f"bundled ffmpeg DPI awareness is {report['ffmpeg_dpi_awareness']}, expected 2")
if "recording" not in report:
    problems.append("recording failed: " + report.get("error", "unknown"))
else:
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", report["recording"]], capture_output=True, text=True).stderr
    print(info)
    for needed in ("Video: h264", "Audio: aac"):
        if needed not in info:
            problems.append(f"recording has no {needed}")
if problems:
    sys.exit("SELF-TEST FAILED: " + "; ".join(problems))
print("self-test OK")
