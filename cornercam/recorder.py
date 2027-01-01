"""Runs ffmpeg as a child process and turns it into start/stop calls."""

from __future__ import annotations

import contextlib
import os
import subprocess
import threading
import time
from collections import deque
from datetime import datetime

from .failures import explain_failure
from .ffmpeg_cmd import (
    InputBackend,
    build_preview_command,
    build_record_command,
    build_remux_command,
)
from .ffmpeg_locator import supports_isync
from .model import RecordingConfig
from .winutil import CREATE_NO_WINDOW

STARTUP_GRACE_SECONDS = 2.0
STOP_TIMEOUT_SECONDS = 20
REMUX_TIMEOUT_SECONDS = 120
PREVIEW_TIMEOUT_SECONDS = 20
LOG_TAIL_LINES = 25
LOG_DRAIN_SECONDS = 0.2


class RecorderError(RuntimeError):
    pass


def failure_message(summary: str, log: str) -> str:
    cause = explain_failure(log)
    return "\n\n".join(part for part in (cause, f"{summary}:\n{log}") if part)


def _discard(path: str) -> None:
    """Remove a useless leftover; failing to do so changes nothing for the user."""
    with contextlib.suppress(OSError):
        os.remove(path)


def _close_pipes(process: subprocess.Popen) -> None:
    for pipe in (process.stdin, process.stderr):
        if pipe and not pipe.closed:
            # closing stdin flushes an unsent "q", which fails if ffmpeg is already gone
            with contextlib.suppress(OSError):
                pipe.close()


def default_output_stem(output_dir: str) -> str:
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return os.path.join(output_dir, f"CornerCam_{stamp}")


class Recorder:
    def __init__(self, ffmpeg: str, backend: InputBackend | None = None) -> None:
        self._ffmpeg = ffmpeg
        self._backend = backend
        self._process: subprocess.Popen | None = None
        self._log: deque[str] = deque(maxlen=LOG_TAIL_LINES)
        self._started_at = 0.0
        self._stem = ""

    @property
    def is_recording(self) -> bool:
        return self._process is not None

    @property
    def has_died(self) -> bool:
        """True when ffmpeg quit by itself while we still think we are recording."""
        return self._process is not None and self._process.poll() is not None

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self._started_at if self._process else 0.0

    def start(self, config: RecordingConfig, output_dir: str, stem: str | None = None) -> str:
        """Begin recording; returns the final .mp4 path."""
        if self._process is not None:
            raise RecorderError("already recording")
        try:
            os.makedirs(output_dir, exist_ok=True)
        except OSError as error:
            raise RecorderError(f"Cannot use the 'Save to' folder '{output_dir}': {error.strerror or error}") from error
        self._stem = stem or default_output_stem(output_dir)
        command = build_record_command(self._ffmpeg, config, self._stem + ".mkv", self._backend, sync=supports_isync(self._ffmpeg))
        self._log.clear()
        self._process = self._spawn(command)
        self._started_at = time.monotonic()
        self._fail_fast_if_dead()
        return self._stem + ".mp4"

    def _spawn(self, command: list[str]) -> subprocess.Popen:
        try:
            process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW,
            )  # fmt: skip
        except OSError as error:
            raise RecorderError(f"could not start ffmpeg ({self._ffmpeg}): {error}") from error
        threading.Thread(target=self._drain_stderr, args=(process,), daemon=True).start()
        return process

    def _drain_stderr(self, process: subprocess.Popen) -> None:
        try:
            for raw in iter(process.stderr.readline, b""):
                self._log.append(raw.decode("utf-8", errors="replace").rstrip())
        except ValueError:
            return  # the pipe was closed by stop() after ffmpeg exited

    def _fail_fast_if_dead(self) -> None:
        deadline = time.monotonic() + STARTUP_GRACE_SECONDS
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                process, self._process = self._process, None
                time.sleep(LOG_DRAIN_SECONDS)
                _close_pipes(process)
                raise RecorderError(failure_message("ffmpeg stopped immediately", self.log_text()))
            time.sleep(0.05)

    def log_text(self) -> str:
        return "\n".join(self._log)

    def stop(self) -> str:
        """Finish the recording and return the path of the finished file."""
        process = self._process
        if process is None:
            raise RecorderError("not recording")
        self._process = None
        self._ask_to_quit(process)
        mkv, mp4 = self._stem + ".mkv", self._stem + ".mp4"
        if not os.path.isfile(mkv) or os.path.getsize(mkv) == 0:
            _discard(mkv)
            raise RecorderError(failure_message("no video was written", self.log_text()))
        return self._remux(mkv, mp4)

    def _ask_to_quit(self, process: subprocess.Popen) -> None:
        try:
            process.stdin.write(b"q\n")
            process.stdin.flush()
            process.wait(timeout=STOP_TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            process.wait()
        finally:
            _close_pipes(process)

    def _remux(self, mkv: str, mp4: str) -> str:
        """Convert to MP4; on any failure keep the MKV, which is complete and playable."""
        if not self._run_remux(mkv, mp4):
            _discard(mp4)
            return mkv
        _discard(mkv)
        return mp4

    def _run_remux(self, mkv: str, mp4: str) -> bool:
        command = build_remux_command(self._ffmpeg, mkv, mp4)
        try:
            run = subprocess.run(
                command, capture_output=True, timeout=REMUX_TIMEOUT_SECONDS,
                creationflags=CREATE_NO_WINDOW, check=False,
            )  # fmt: skip
        except (OSError, subprocess.TimeoutExpired):
            return False
        return run.returncode == 0 and os.path.isfile(mp4)


def render_preview(ffmpeg: str, config: RecordingConfig, output_png: str, backend: InputBackend | None = None) -> None:
    """Write a single composited frame to ``output_png``."""
    command = build_preview_command(ffmpeg, config, output_png, backend)
    try:
        run = subprocess.run(
            command, capture_output=True, text=True, errors="replace",
            timeout=PREVIEW_TIMEOUT_SECONDS, creationflags=CREATE_NO_WINDOW, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired as error:
        raise RecorderError("preview timed out") from error
    except OSError as error:
        raise RecorderError(f"could not start ffmpeg ({ffmpeg}): {error}") from error
    if run.returncode != 0 or not os.path.isfile(output_png):
        raise RecorderError("preview failed:\n" + run.stderr[-800:])
