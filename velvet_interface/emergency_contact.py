# SPDX-License-Identifier: GPL-3.0-only
"""Ephemeral local drafts and simulated receipts. No delivery transport."""
import json
import os
import re
import stat
import time
from uuid import uuid4

from velvet_interface.emergency_location import FreshLocation, location_lines

MESSAGES = {
    "Driver": "The driver needs help. Please call me now.",
    "Passenger": "A passenger needs help. Please call me now.",
    "Bystander": "Someone outside the vehicle needs help. Please call me now.",
}


def approved_contacts(path):
    """The local account owns this list. Only opaque identifiers and aliases."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                return {}
            raw = stream.read(4097)
        if len(raw) > 4096:
            return {}
        entries = json.loads(raw.decode("utf-8"))
        if type(entries) is not list or not 1 <= len(entries) <= 6:
            return {}
        contacts = {}
        names = set()
        for entry in entries:
            if type(entry) is not dict or set(entry) != {"id", "alias", "approved"}:
                return {}
            key, name = entry["id"], entry["alias"]
            if (not re.fullmatch("[a-z][a-z0-9_-]{0,23}", key)
                    or not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,17}", name)
                    or name.strip() != name or name.casefold() in names
                    or key in contacts or entry["approved"] is not True):
                return {}
            names.add(name.casefold())
            contacts[key] = name
        return contacts
    except (OSError, ValueError, TypeError, RecursionError):
        return {}


class ContactDraft:
    def __init__(self, path, snapshot, owner, clock=time.monotonic):
        self.path = path
        self.snapshot = snapshot
        self.owner = owner
        self.clock = clock
        self.clear()

    def clear(self, state="idle"):
        self.state = state
        self.recipient = self.alias = self.text = self.position = self.ticket = None
        self.deadline = None

    def contacts(self):
        return approved_contacts(self.path) if self.owner() else {}

    def _position(self):
        if self.snapshot is not None:
            fix = location_lines(self.snapshot)
            if isinstance(fix, FreshLocation):
                return fix.coordinates
        return None

    def review(self, recipient, alias, who, include_gps):
        self.clear()
        if (not alias or self.contacts().get(recipient) != alias
                or who not in MESSAGES or type(include_gps) is not bool):
            self.clear("blocked")
            return
        position = self._position() if include_gps else None
        if include_gps and not position:
            self.clear("gps_changed")
            return
        self.recipient, self.alias, self.position = recipient, alias, position
        self.text = MESSAGES[who] + ("\nGPS at review: " + position if position else "")
        self.deadline = self.clock() + 30
        self.state = "review"

    def poll(self):
        if self.deadline is not None:
            if self.contacts().get(self.recipient) != self.alias:
                self.clear("blocked")
            elif self.clock() >= self.deadline:
                self.clear("unconfirmed" if self.state == "waiting" else "expired")
            elif self.state == "review" and self.position and self.position != self._position():
                self.clear("gps_changed")
        return self.state

    def practice(self):
        if self.poll() != "review":
            return None
        self.state = "waiting"
        self.deadline = self.clock() + 10
        self.ticket = uuid4().hex
        self.text = self.position = None
        return self.ticket

    def simulate(self, ticket, result):
        if (self.poll() != "waiting" or self.ticket != ticket
                or result not in ("delivered", "failed")):
            return False
        self.clear(result)
        return True
