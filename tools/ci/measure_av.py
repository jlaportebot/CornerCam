"""CI only: record with the old and new commands and compare smoothness and A/V offset.

python tools/ci/measure_av.py ffmpeg.exe

Needs the virtual camera, cable and a 1920x1080 primary screen. Exits non-zero when the
shipped command with a camera misses the targets.
"""

from __future__ import annotations

import array
import dataclasses
import itertools
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from calibrate_av import calibrate  # noqa: E402

from cornercam.devices import default_screen, list_av_devices, screen_choices  # noqa: E402
from cornercam.ffmpeg_cmd import build_record_command  # noqa: E402
from cornercam.model import RecordingConfig  # noqa: E402
from cornercam.preflight import preflight  # noqa: E402
from cornercam.winutil import set_dpi_aware  # noqa: E402

SECONDS = 10
FPS = 30
SKIP_FRAMES = 2 * FPS  # devices are still opening
WIDTH, HEIGHT = 480, 270  # analysis size, a quarter of 1080p
SCREEN_BAR = (0, 120, 480, 30)
SCREEN_FLASH = (25, 25, 100, 75)
CAMERA_BAR = (360, 250, 114, 12)
CAMERA_FLASH = (370, 205, 95, 20)
SAMPLE_RATE = 8000
WINDOW = SAMPLE_RATE // 100
MAX_FREEZE, MIN_UNIQUE_RATIO, MAX_OFFSET_MS = 4, 0.85, 100
# name: (screen queue, alignment, camera mode, camera); alignment is None, "isync" or "clock"
VARIANTS = {
    "before-nocam": (False, None, False, False),
    "before-cam": (False, None, False, True),
    "isync-cam": (True, "isync", True, True),
    "clock-nocam": (True, "clock", True, False),
    "clock-cam": (True, "clock", True, True),
}


def align_on_wall_clock(command: list[str]) -> None:
    """Keep the devices' wall-clock stamps and subtract one shared origin in the filters."""
    origin = f"{time.time():.3f}"
    command.insert(command.index("-y") + 1, "-copyts")
    at = command.index("-filter_complex") + 1
    graph = command[at].replace("[0:v]", f"[0:v]setpts=PTS-{origin}/TB,")
    command[at] = graph.replace("[1:v]", f"[1:v]setpts=PTS-{origin}/TB,")
    if "-af" in command:
        audio = command.index("-af") + 1
        command[audio] = f"asetpts=PTS-{origin}/TB,{command[audio]}"


def command_for(ffmpeg: str, config: RecordingConfig, path: str, queue: bool, align: str | None) -> list[str]:
    command = build_record_command(ffmpeg, config, path, sync=align == "isync")
    if align == "clock":
        align_on_wall_clock(command)
    command[command.index("-loglevel") + 1] = "info"
    if not queue:
        first = command.index("-thread_queue_size")
        del command[first : first + 2]
    return command


def record(command: list[str]) -> str:
    with tempfile.TemporaryFile("w+", errors="replace") as log:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=log)
        time.sleep(SECONDS + 2)
        process.communicate(b"q\n", timeout=60)
        log.seek(0)
        return log.read()


def decode(ffmpeg: str, path: str, options: list[str]) -> bytes:
    command = [ffmpeg, "-v", "error", "-i", path, *options, "-"]
    return subprocess.run(command, capture_output=True, check=True).stdout


def region(frame: bytes, box: tuple[int, int, int, int]) -> bytes:
    x, y, width, height = box
    return b"".join(frame[row * WIDTH + x : row * WIDTH + x + width] for row in range(y, y + height))


def smoothness(frames: list[bytes], box) -> tuple[int, int]:
    """(distinct pictures per second of video, longest run of repeated frames)."""
    parts = [region(frame, box) for frame in frames[SKIP_FRAMES:]]
    longest = run = changes = 0
    for before, after in itertools.pairwise(parts):
        moved = sum(abs(a - b) > 40 for a, b in zip(before, after, strict=True)) > 4
        changes += moved
        run = 0 if moved else run + 1
        longest = max(longest, run)
    return round(changes * FPS / max(1, len(parts) - 1)), longest


def rising_edges(levels: list[bool], rate: float) -> list[float]:
    return [i / rate for i in range(1, len(levels)) if levels[i] and not levels[i - 1]]


def flashes(frames: list[bytes], box) -> list[float]:
    return rising_edges([statistics.fmean(region(frame, box)) > 150 for frame in frames], FPS)


def beeps(ffmpeg: str, path: str) -> list[float]:
    options = ["-vn", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le"]
    samples = array.array("h", decode(ffmpeg, path, options))
    loud = [max(map(abs, samples[i : i + WINDOW]), default=0) > 3000 for i in range(0, len(samples), WINDOW)]
    return rising_edges(loud, SAMPLE_RATE / WINDOW)


def offset_ms(screen: list[float], other: list[float]) -> int | None:
    """Median of (other - screen) between nearest events; None if either is missing."""
    gaps = [min((t - s for t in other), key=abs) for s in screen if other]
    gaps = [gap for gap in gaps if abs(gap) < 1.0]
    return round(statistics.median(gaps) * 1000) if gaps else None


def analyse(ffmpeg: str, path: str, with_camera: bool) -> dict:
    raw = decode(ffmpeg, path, ["-an", "-vf", f"scale={WIDTH}:{HEIGHT},format=gray", "-f", "rawvideo"])
    size = WIDTH * HEIGHT
    frames = [raw[i : i + size] for i in range(0, len(raw), size)]
    screen = flashes(frames, SCREEN_FLASH)
    print("    flashes", [round(t, 2) for t in screen[:5]], "beeps", [round(t, 2) for t in beeps(ffmpeg, path)[:5]])
    unique, freeze = smoothness(frames, SCREEN_BAR)
    result = {"unique/s": unique, "freeze": freeze, "audio_ms": offset_ms(screen, beeps(ffmpeg, path))}
    if with_camera:
        result["cam_unique/s"], result["cam_freeze"] = smoothness(frames, CAMERA_BAR)
        result["cam_ms"] = offset_ms(screen, flashes(frames, CAMERA_FLASH))
    return result


def base_config(ffmpeg: str) -> RecordingConfig:
    devices = list_av_devices(ffmpeg)
    config = RecordingConfig(
        area=default_screen(screen_choices((1920, 1080))),
        camera=next(d for d in devices.cameras if d.name == "Unity Video Capture"),
        microphone=next(d for d in devices.microphones if d.name.startswith("CABLE Output")),
        camera_percent=24,
        fps=FPS,
    )
    return preflight(ffmpeg, config)


def run_variant(ffmpeg: str, checked: RecordingConfig, name: str, folder: str) -> dict:
    queue, align, mode, camera = VARIANTS[name]
    config = dataclasses.replace(checked, camera=checked.camera if camera else None, camera_mode=checked.camera_mode if mode else None)
    path = os.path.join(folder, f"{name}.mkv")
    log = record(command_for(ffmpeg, config, path, queue, align))
    result = analyse(ffmpeg, path, camera)
    print(f"{name:13} {result}  input start times: {re.findall(r'start: ([0-9.]+)', log)}", flush=True)
    return result


def misses(results: dict) -> list[str]:
    cam, plain = results["clock-cam"], results["clock-nocam"]
    checks = {
        "longest freeze": cam["freeze"] <= MAX_FREEZE,
        "unique frames": cam["unique/s"] >= MIN_UNIQUE_RATIO * plain["unique/s"],
        "audio offset": cam["audio_ms"] is not None and abs(cam["audio_ms"]) < MAX_OFFSET_MS,
        "camera offset": cam["cam_ms"] is not None and abs(cam["cam_ms"]) < MAX_OFFSET_MS,
    }
    return [name for name, passed in checks.items() if not passed]


def main(ffmpeg: str) -> int:
    set_dpi_aware()
    probe = os.path.join(ROOT, "tools", "ci", "av_probe.py")
    env = {**os.environ, "PYTHONPATH": ROOT}
    signals = [subprocess.Popen([sys.executable, probe, kind], env=env) for kind in ("stage", "camera", "beep")]
    try:
        time.sleep(4)
        checked = base_config(ffmpeg)
        print(f"camera mode: {checked.camera_mode}")
        print(f"device latencies (ms after the event): {calibrate(ffmpeg, checked)}", flush=True)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            results = {name: run_variant(ffmpeg, checked, name, folder) for name in VARIANTS}
    finally:
        for process in signals:
            process.kill()
    missed = misses(results)
    print("targets met" if not missed else f"MISSED: {', '.join(missed)}")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
