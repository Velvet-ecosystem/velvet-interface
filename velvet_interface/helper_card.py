# SPDX-License-Identifier: GPL-3.0-only
"""One owner-delegated local display. No incident or action authority."""
import os
import secrets
import time
from datetime import date, datetime, timezone

SEATS = ("Driver", "Front passenger", "Rear left", "Rear centre", "Rear right")


def _receipt(root, event):
    # Local rotation is unnecessary: retain only the most recent decision.
    import tempfile
    fd, name = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(datetime.now(timezone.utc).isoformat() + " " + event + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, root / "helper-last-event")
    finally:
        if os.path.exists(name):
            os.unlink(name)


class HelperCard:
    """Keep only the authorized projection in memory, never the owner's key."""
    def __init__(self, clock=time.monotonic, wall=time.time):
        self.clock, self.wall = clock, wall
        self.cancel()

    def cancel(self):
        self.state = "closed"
        self.source = self.blob = self.review_by = None
        self.label = self.code = self.content = self.seat = None
        self.start = self.wall_start = self.incident = None
        self.attempts = 0

    def arm(self, preview, seat):
        self.cancel()
        if seat not in SEATS:
            raise ValueError("Select a seat")
        label = preview.label
        content = preview.authorize_helper()
        self.source, self.blob, self.review_by = preview.vault, preview.blob, preview.review_by
        self.label, self.content, self.seat = label, content, seat
        self.code = "%08d" % secrets.randbelow(100000000)
        self.start, self.wall_start = self.clock(), self.wall()
        self.state = "armed"
        return self.code

    def _valid(self):
        return (self.source._read() == self.blob and date.today() <= self.review_by
                and 0 <= self.clock() - self.start < 7200
                and 0 <= self.wall() - self.wall_start < 7200)

    def current(self):
        if self.state == "closed":
            return False
        try:
            with self.source._locked():
                if self._valid():
                    return True
        except Exception:
            pass
        self.cancel()
        return False

    def identify(self, code, seat, label):
        if self.state != "armed" or not self.current():
            return False
        self.attempts += 1
        if not (isinstance(code, str) and code.isascii()
                and secrets.compare_digest(code, self.code)
                and seat == self.seat and label == self.label):
            if self.attempts >= 3:
                self.cancel()
            return False
        self.state = "identified"
        self.code = self.label = None
        self.incident = self.clock()
        return True

    def display(self, confirmed):
        if (confirmed is not True or self.state != "identified"
                or not 0 <= self.clock() - self.incident < 30):
            self.cancel()
            return None
        try:
            with self.source._locked():
                if not self._valid():
                    self.cancel()
                    return None
                _receipt(self.source.root, "manual-helper-display-authorized")
                text, self.content = self.content, None
                self.state = "displaying"
                return text
        except Exception:
            self.cancel()
            return None
