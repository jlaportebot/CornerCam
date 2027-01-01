"""CI only: how late each device stamps the probe's events on the shared wall clock.

A perfectly aligned recording shows (device latency - screen latency) as its offset.
"""

from __future__ import annotations

import itertools
import re
import statistics
import subprocess
import time

from cornercam.ffmpeg_cmd import WindowsBackend
from cornercam.model import RecordingConfig

PERIOD = 2.0
_SAMPLE = re.compile(r"pts_time:(?P<time>-?[\d.]+)\s+lavfi\.\S+=(?P<value>\S+)")
VIDEO = "setpts=PTS-{origin}/TB,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-"
AUDIO = "asetpts=PTS-{origin}/TB,asetnsamples=480,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-"


def latency_ms(ffmpeg: str, source: list[str], flag: str, graph: str, threshold: float) -> int | None:
    origin = int(time.time() // PERIOD * PERIOD)
    limit = ["-frames:v", "210"] if flag == "-vf" else ["-frames:a", "700"]
    command = [ffmpeg, "-v", "error", "-copyts", *source, flag, graph.format(origin=origin), *limit, "-f", "null", "-"]
    output = subprocess.run(command, capture_output=True, text=True, timeout=90, check=False).stdout
    samples = [(float(m["time"]), float(m["value"]) > threshold) for m in _SAMPLE.finditer(output)]
    onsets = [t for (_, was), (t, now) in itertools.pairwise(samples) if now and not was]
    if not onsets:
        return None
    return round(statistics.median((t + PERIOD / 2) % PERIOD - PERIOD / 2 for t in onsets) * 1000)


def calibrate(ffmpeg: str, config: RecordingConfig) -> dict[str, int | None]:
    backend = WindowsBackend()
    screen = [*backend.screen_args(config)]
    camera = backend.camera_args(config.camera, config)
    microphone = backend.microphone_args(config.microphone, config.microphone_format)
    return {
        "screen": latency_ms(ffmpeg, screen, "-vf", "crop=380:280:110:110," + VIDEO, 150),
        "camera": latency_ms(ffmpeg, camera, "-vf", "crop=iw:ih/3:0:0," + VIDEO, 150),
        "audio": latency_ms(ffmpeg, microphone, "-af", AUDIO, -20),
    }
