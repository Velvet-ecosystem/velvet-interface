# SPDX-License-Identifier: GPL-3.0-only
"""Operator observations only. No command, sensor or contact access."""
import json
import os
import secrets
import stat
from pathlib import Path

STEPS = (
    ("Caller guide", "Open Ambulance, Fire and Police in turn. Check that the prompts change. "
     "Leave Emergency and return. The selection should clear. Do not dial."),
    ("GPS fix", "Select Show GPS. Compare latitude, longitude and compass directions with a known "
     "parked position. Check for a fresh fix in Checks."),
    ("Location recovery", "With a test feed, verify the spoken digits and landmark. Stop the feed. "
     "Check for LAST KNOWN, no named landmark and expiry at 60 seconds."),
    ("Microphone", "With the input health probe running, speak near the microphone. In Checks, "
     "look for Signal detected. Check for clipping and stale data."),
    ("Spoken prompts", "Start a driver practice alert. Listen for both prompts, 15 seconds apart. "
     "End practice and confirm that the speaker goes quiet."),
    ("Voice reply", "In practice, tap Voice reply and wait for Listening. Say “I am okay”. "
     "Confirm the reply ends the countdown. Repeat with an unclear phrase."),
    ("Unanswered prompts", "In Driver alert, wait through both prompts. Check that the status stays "
     "unknown, Sarah shows manual review and Charlotte keeps controls disabled."),
    ("Passenger assistance", "During a check-in, tap Passenger assist. Confirm the countdown stops, "
     "status stays unknown and the caller guide opens on request."),
    ("Paired phone", "After both driver prompts expire, offer phone practice. On the paired device "
     "request the disabled keypad. Check the preview reply. Do not dial."),
    ("Phone fallback", "Leave a practice request unanswered. Verify timeout and choose Use another "
     "phone. Confirm the manual script opens without a retry."),
    ("Medical privacy", "Use a synthetic card only. Verify only approved fields appear. Hide it, "
     "then check that a used helper code cannot reopen the card."),
    ("Contact drafts", "Use a synthetic contact in local preview only. Check that location is optional "
     "and closing the draft clears it. Do not send or transfer it."),
    ("Restart recovery", "With practice continuity enabled, leave a check-in open and restart Founder. "
     "Verify the interruption notice. No timer, audio or request should restart."),
)
RESULTS = ("Untested", "Bench pass", "Simulated", "Issue", "Skipped")
FILE = "temperance-commissioning-v1.json"


class Checklist:
    def __init__(self, directory=None):
        self.index = 0
        self.results = [RESULTS[0]] * len(STEPS)
        self.fd = None
        if directory is None:
            return
        import fcntl

        self.fd = os.open(Path(directory), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(self.fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError("Expected private directory")
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._load()
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def _load(self):
        try:
            source = os.open(FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except FileNotFoundError:
            return
        with os.fdopen(source, "rb") as stream:
            info = os.fstat(source)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 2048):
                raise ValueError("Unsafe checklist")
            data = json.loads(stream.read(2049))
        if (type(data) is not dict or set(data) != {"index", "results"}
                or type(data["index"]) is not int or not 0 <= data["index"] < len(STEPS)
                or type(data["results"]) is not list or len(data["results"]) != len(STEPS)
                or any(value not in RESULTS for value in data["results"])):
            raise ValueError("Invalid checklist")
        self.index, self.results = data["index"], data["results"]

    def change(self, index, result=None, *, reset=False):
        if not 0 <= index < len(STEPS) or result is not None and result not in RESULTS:
            raise ValueError("Invalid entry")
        results = [RESULTS[0]] * len(STEPS) if reset else self.results.copy()
        if result is not None:
            results[index] = result
        if self.fd is not None:
            temporary = FILE + "." + secrets.token_hex(8)
            target = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=self.fd)
            try:
                with os.fdopen(target, "w") as stream:
                    json.dump({"index": index, "results": results}, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, FILE, src_dir_fd=self.fd, dst_dir_fd=self.fd)
                os.fsync(self.fd)
            finally:
                try:
                    os.unlink(temporary, dir_fd=self.fd)
                except FileNotFoundError:
                    pass
        self.index, self.results = index, results

    def next_open(self):
        for offset in range(1, len(STEPS) + 1):
            index = (self.index + offset) % len(STEPS)
            if self.results[index] != "Bench pass":
                return index
        return None
