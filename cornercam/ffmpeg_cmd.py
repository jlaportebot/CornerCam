"""Builds the single ffmpeg command line that does all the work."""

from __future__ import annotations

from typing import Protocol

from .model import Corner, RecordingConfig

MIN_CAMERA_PERCENT = 8
MAX_CAMERA_PERCENT = 45
PREVIEW_WIDTH = 640
CRF = "23"
AUDIO_BITRATE = "160k"


class InputBackend(Protocol):
    """Where the raw frames and samples come from (gdigrab/dshow on Windows)."""

    def screen_args(self, config: RecordingConfig) -> list[str]: ...

    def camera_args(self, name: str, config: RecordingConfig) -> list[str]: ...

    def microphone_args(self, name: str) -> list[str]: ...


class WindowsBackend:
    def screen_args(self, config: RecordingConfig) -> list[str]:
        area = config.area
        return [
            "-f", "gdigrab", "-framerate", str(config.fps), "-draw_mouse", "1",
            "-offset_x", str(area.x), "-offset_y", str(area.y),
            "-video_size", f"{area.width}x{area.height}", "-i", "desktop",
        ]  # fmt: skip

    def camera_args(self, name: str, config: RecordingConfig) -> list[str]:
        return [
            "-f", "dshow", "-rtbufsize", "256M", "-thread_queue_size", "512",
            "-use_wallclock_as_timestamps", "1", "-i", f"video={name}",
        ]  # fmt: skip

    def microphone_args(self, name: str) -> list[str]:
        return [
            "-f", "dshow", "-thread_queue_size", "512",
            "-use_wallclock_as_timestamps", "1", "-i", f"audio={name}",
        ]  # fmt: skip


def even(value: float) -> int:
    """Round down to an even number; yuv420p cannot encode odd dimensions."""
    return max(2, int(value) // 2 * 2)


def output_size(config: RecordingConfig) -> tuple[int, int]:
    width, height = config.area.width, config.area.height
    target = config.output_height
    if target and target < height:
        width = width * target / height
        height = target
    return even(width), even(height)


def camera_width(config: RecordingConfig) -> int:
    percent = min(MAX_CAMERA_PERCENT, max(MIN_CAMERA_PERCENT, config.camera_percent))
    return even(output_size(config)[0] * percent / 100)


def overlay_position(corner: Corner, margin: int) -> str:
    x = str(margin) if corner in (Corner.TOP_LEFT, Corner.BOTTOM_LEFT) else f"main_w-overlay_w-{margin}"
    y = str(margin) if corner in (Corner.TOP_LEFT, Corner.TOP_RIGHT) else f"main_h-overlay_h-{margin}"
    return f"x={x}:y={y}"


def video_filter(config: RecordingConfig, with_camera: bool) -> str:
    width, height = output_size(config)
    screen = f"[0:v]scale={width}:{height},setsar=1"
    if not with_camera:
        return f"{screen}[vout]"
    mirror = "hflip," if config.mirror_camera else ""
    camera = f"[1:v]{mirror}scale={camera_width(config)}:-2,setsar=1[cam]"
    position = overlay_position(config.corner, config.margin_px)
    return f"{screen}[bg];{camera};[bg][cam]overlay={position}:eof_action=pass[vout]"


def build_inputs(config: RecordingConfig, backend: InputBackend, with_audio: bool = True) -> tuple[list[str], bool, int | None]:
    """Return input args, whether a camera is present, and the audio input index."""
    args = backend.screen_args(config)
    index = 1
    has_camera = config.camera is not None
    if has_camera:
        args += backend.camera_args(config.camera, config)
        index += 1
    audio_index = None
    if with_audio and config.microphone is not None:
        args += backend.microphone_args(config.microphone)
        audio_index = index
    return args, has_camera, audio_index


def build_record_command(ffmpeg: str, config: RecordingConfig, output_path: str, backend: InputBackend | None = None) -> list[str]:
    """Command that records to ``output_path`` until it receives ``q`` on stdin."""
    backend = backend or WindowsBackend()
    inputs, has_camera, audio_index = build_inputs(config, backend)
    command = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-y", *inputs]
    command += ["-filter_complex", video_filter(config, has_camera), "-map", "[vout]"]
    if audio_index is None:
        command += ["-an"]
    else:
        command += ["-map", f"{audio_index}:a", "-af", "aresample=async=1000:first_pts=0"]
        command += ["-c:a", "aac", "-b:a", AUDIO_BITRATE]
    command += ["-fps_mode", "cfr", "-r", str(config.fps)]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", CRF, "-pix_fmt", "yuv420p"]
    return [*command, output_path]


def build_preview_command(ffmpeg: str, config: RecordingConfig, output_png: str, backend: InputBackend | None = None) -> list[str]:
    """Command that renders one composited frame, exactly as a recording would."""
    backend = backend or WindowsBackend()
    inputs, has_camera, _ = build_inputs(config, backend, with_audio=False)
    graph = video_filter(config, has_camera).replace("[vout]", "[full]")
    graph += f";[full]scale={PREVIEW_WIDTH}:-2[vout]"
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *inputs]
    command += ["-filter_complex", graph, "-map", "[vout]", "-frames:v", "1"]
    return [*command, output_png]


def build_remux_command(ffmpeg: str, source: str, destination: str) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", source,
        "-c", "copy", "-movflags", "+faststart", destination,
    ]  # fmt: skip
