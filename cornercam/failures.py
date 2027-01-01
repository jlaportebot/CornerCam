"""Turns ffmpeg's log into a plain sentence about what went wrong."""

from __future__ import annotations

_CAUSES = (
    (("No space left on device", "There is not enough space on the disk"), "The disk is full. Free some space and record again."),
    (("Permission denied", "Access is denied"), "Windows did not allow writing the file. Choose another 'Save to' folder."),
    (
        ("I/O error", "Could not run graph", "Error during demuxing"),
        "A camera, microphone or screen stopped responding. It may have been unplugged or taken by another app.",
    ),
)


def explain_failure(log: str) -> str:
    """The likely cause, or an empty string when the log shows nothing recognised."""
    return next((message for needles, message in _CAUSES if any(needle in log for needle in needles)), "")
