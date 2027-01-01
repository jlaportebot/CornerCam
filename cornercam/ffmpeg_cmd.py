"""Builds the single ffmpeg command line that does all the work."""

from __future__ import annotations

from typing import Protocol

from .model import AudioFormat, Corner, Device, RecordingConfig, VideoMode

MIN_CAMERA_PERCENT = 8
MAX_CAMERA_PERCENT = 45
PREVIEW_WIDTH = 640
CRF = "23"
AUDIO_BITRATE = "160k"
AUDIO_BUFFER_MS = "50"
MIN_SCREEN_QUEUE = 8
SCREEN_QUEUE_BYTES = 768 * 1024 * 1024
BYTES_PER_SCREEN_PIXEL = 4


class InputBackend(Protocol):
    """Where the raw frames and samples come from (gdigrab/dshow on Windows)."""

    def screen_args(self, config: RecordingConfig) -> list[str]: ...

    def camera_args(self, device: Device, config: RecordingConfig) -> list[str]: ...

    def microphone_args(self, device: Device, audio_format: AudioFormat | None) -> list[str]: ...


def device_number_args(kind: str, device: Device) -> list[str]:
    return [f"-{kind}_device_number", str(device.number)] if device.number else []


def audio_format_args(audio_format: AudioFormat | None) -> list[str]:
    """Explicit formats: some drivers report no default format, and then ffmpeg
    fails with "Could not find output pin from audio only capture device"."""
    if audio_format is None:
        return []
    return [
        "-sample_rate", str(audio_format.rate),
        "-sample_size", str(audio_format.bits),
        "-channels", str(audio_format.channels),
    ]  # fmt: skip


def camera_mode_args(mode: VideoMode | None) -> list[str]:
    if mode is None:
        return []
    kind = ["-vcodec", mode.codec] if mode.codec else ["-pixel_format", mode.pixel_format]
    return ["-video_size", f"{mode.width}x{mode.height}", "-framerate", mode.fps, *kind]


class WindowsBackend:
    def screen_args(self, config: RecordingConfig) -> list[str]:
        area = config.area
        return [
            "-f", "gdigrab", "-framerate", str(config.fps), "-draw_mouse", "1",
            "-offset_x", str(area.x), "-offset_y", str(area.y),
            "-video_size", f"{area.width}x{area.height}", "-i", "desktop",
        ]  # fmt: skip

    def camera_args(self, device: Device, config: RecordingConfig) -> list[str]:
        return [
            "-f", "dshow", "-rtbufsize", "256M", "-thread_queue_size", "512",
            "-use_wallclock_as_timestamps", "1", *camera_mode_args(config.camera_mode),
            *device_number_args("video", device), "-i", f"video={device.name}",
        ]  # fmt: skip

    def microphone_args(self, device: Device, audio_format: AudioFormat | None) -> list[str]:
        return [
            "-f", "dshow", "-thread_queue_size", "512", "-audio_buffer_size", AUDIO_BUFFER_MS,
            "-use_wallclock_as_timestamps", "1", *audio_format_args(audio_format),
            *device_number_args("audio", device), "-i", f"audio={device.name}",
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


def screen_queue_size(config: RecordingConfig) -> int:
    """About a second of screen frames, so a slow-to-deliver input never stalls the grab.

    ffmpeg's default holds only 8. The memory cap matters for 4K and multi-monitor areas.
    """
    frame_bytes = max(1, config.area.width * config.area.height * BYTES_PER_SCREEN_PIXEL)
    return max(MIN_SCREEN_QUEUE, min(config.fps, SCREEN_QUEUE_BYTES // frame_bytes))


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


def build_inputs(
    config: RecordingConfig, backend: InputBackend, with_audio: bool = True, sync: bool = False
) -> tuple[list[str], bool, int | None]:
    """Return input args, whether a camera is present, and the audio input index.

    ffmpeg starts every input at 0, but the camera and microphone open about a second
    after the screen, so face and voice would run ahead. All three are stamped with the
    wall clock, and ``-isync 0`` shifts each device by its real start after the screen.
    """
    align = ["-isync", "0"] if sync else []
    args = ["-thread_queue_size", str(screen_queue_size(config)), *backend.screen_args(config)]
    index = 1
    has_camera = config.camera is not None
    if has_camera:
        args += [*align, *backend.camera_args(config.camera, config)]
        index += 1
    audio_index = None
    if with_audio and config.microphone is not None:
        args += [*align, *backend.microphone_args(config.microphone, config.microphone_format)]
        audio_index = index
    return args, has_camera, audio_index


def build_record_command(
    ffmpeg: str, config: RecordingConfig, output_path: str, backend: InputBackend | None = None, sync: bool = False
) -> list[str]:
    """Command that records to ``output_path`` until it receives ``q`` on stdin."""
    backend = backend or WindowsBackend()
    inputs, has_camera, audio_index = build_inputs(config, backend, sync=sync)
    command = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-y", *inputs]
    command += ["-filter_complex", video_filter(config, has_camera), "-map", "[vout]"]
    if audio_index is None:
        command += ["-an"]
    else:
        command += ["-map", f"{audio_index}:a", "-af", "aresample=async=1000:first_pts=0"]
        command += ["-c:a", "aac", "-b:a", AUDIO_BITRATE]
    command += ["-fps_mode", "cfr", "-r", str(config.fps)]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", CRF, "-pix_fmt", "yuv420p"]
    # write packets straight to disk so a crash or full disk keeps everything up to that moment
    return [*command, "-flush_packets", "1", output_path]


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
