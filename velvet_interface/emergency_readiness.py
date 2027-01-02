# SPDX-License-Identifier: GPL-3.0-only
"""Read-only Founder diagnostics. Only fixed display strings leave this module."""
import time
from importlib.util import find_spec

from .emergency_location import ERRORS, FreshLocation, MISSING, _read, project_fix
from .microphone_input_live_status import project_microphone_input


def sensor_checks(path, *, now=None, wall=None):
    try:
        document = _read(path, 1024 * 1024)
    except ERRORS:
        return "No snapshot", "No snapshot"
    now = time.monotonic() if now is None else now
    wall = time.time() if wall is None else wall
    lines, _ = project_fix(document, monotonic=now, wall=wall)
    gps = ("Fresh fix" if isinstance(lines, FreshLocation) else
           "No usable fix" if lines == MISSING else "Last known only")
    try:
        mic = project_microphone_input(document, now, wall=wall)
        if mic.state == "STALE":
            return gps, "Stale or invalid time"
        if mic.state == "FAILED":
            return gps, "Input probe failed"
        if not mic.available:
            return gps, "No valid report"
        if mic.clipping_channels:
            return gps, "Clipping detected"
        if mic.digital_silence_channels:
            return gps, "Digital silence detected"
        if mic.state != "ONLINE":
            return gps, "Input degraded"
        return gps, "Signal detected" if mic.active_channels else "Quiet input"
    except ERRORS:
        return gps, "No valid report"


def voice_check(model):
    if not model:
        return "Off"
    try:
        if not model.is_dir():
            return "Model folder missing"
        if any(find_spec(name) is None for name in ("vosk", "sounddevice")):
            return "Voice package missing"
    except (OSError, ValueError, ImportError):
        return "Setup unavailable"
    return "Configured • untested"


def phone_check(panel, args):
    if args.practice_recovery:
        return "Simulation only"
    if not args.practice_phone:
        return "Practice link off"
    if panel.slot is None:
        return "Listener unavailable"
    if panel.last_result:
        result, started = panel.last_result
        if 0 <= panel.clock() - started < 60:
            return {
                "dialer_preview": "Recent keypad preview",
                "declined": "Recent reply • declined",
                "unavailable": "Phone reported unavailable",
                "timeout": "No recent pickup",
                "unconfirmed": "Reply unconfirmed",
                "revoked": "Pairing revoked",
                "cancelled": "Practice cancelled",
            }.get(result, "Unknown outcome")
    return "Configured • link unverified"


def checks(panel, args, engine):
    gps, mic = sensor_checks(args.body_snapshot)
    if not (args.location_recovery or args.emergency_location):
        gps += " • display off"
    audio = "Off"
    if args.location_recovery or args.practice_audio or args.practice_voice_model:
        audio = "Engine found • untested" if engine else "Voice engine missing"
    review = getattr(panel, "review", None)
    continuity = "Off"
    if review is not None:
        if not panel.launch.isEnabled():
            continuity = "Storage unavailable"
        elif review.marker.state:
            continuity = "Review interruption"
        else:
            continuity = "Marker store open"
    return (gps, mic, audio, voice_check(args.practice_voice_model),
            phone_check(panel, args), continuity, "Manual guide • no dialing")
