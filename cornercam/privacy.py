"""Detects Windows privacy switches that silently block cameras and microphones.

When "Let desktop apps access your camera/microphone" is off, the devices still
show up in the list but ffmpeg cannot open them, so we check and say so plainly.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from .winutil import IS_WINDOWS

CONSENT_STORE = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
CAMERA, MICROPHONE = "webcam", "microphone"
SETTINGS_PAGES = {CAMERA: "ms-settings:privacy-webcam", MICROPHONE: "ms-settings:privacy-microphone"}
FRIENDLY = {CAMERA: "camera", MICROPHONE: "microphone"}
DENY = "Deny"

ValueReader = Callable[[str, str], "str | None"]


def _registry_reader(hive: str, subkey: str) -> str | None:
    import winreg

    root = winreg.HKEY_LOCAL_MACHINE if hive == "HKLM" else winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(root, subkey) as key:
            value, _kind = winreg.QueryValueEx(key, "Value")
            return str(value)
    except OSError:
        return None


def is_blocked(capability: str, read_value: ValueReader | None = None) -> bool:
    """True when the device-wide, per-user or desktop-app switch is set to Deny."""
    if read_value is None:
        if not IS_WINDOWS:
            return False
        read_value = _registry_reader
    base = f"{CONSENT_STORE}\\{capability}"
    switches = [("HKLM", base), ("HKCU", base), ("HKCU", f"{base}\\NonPackaged")]
    return any(read_value(hive, key) == DENY for hive, key in switches)


def blocked_message(capability: str) -> str:
    name = FRIENDLY[capability]
    return (
        f"Windows is blocking {name} access for desktop apps. Open Settings > Privacy & security > "
        f"{name.capitalize()} and turn on '{name.capitalize()} access' and 'Let desktop apps access your {name}'."
    )


def open_privacy_settings(capability: str) -> None:
    if IS_WINDOWS:
        os.startfile(SETTINGS_PAGES[capability])
