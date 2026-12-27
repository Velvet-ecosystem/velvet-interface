# SPDX-License-Identifier: GPL-3.0-only
"""In-memory Founder rehearsal. No transport or phone permissions."""
from time import monotonic
from uuid import uuid4

REQUEST = "velvet.emergency.rehearsal.request.v1"
REPLY = "velvet.emergency.rehearsal.reply.v1"
OUTCOMES = ("unavailable", "declined", "dialer_preview")


class Handoff:
    """One pending, locally timed rehearsal per screen."""

    def __init__(self, clock=monotonic):
        self.clock = clock
        self.reset()

    def reset(self):
        self.state = "idle"
        self.request_id = None
        self.deadline = None

    def _finish(self, state):
        self.reset()
        self.state = state

    def poll(self):
        if self.deadline is not None and self.clock() >= self.deadline:
            self._finish("timeout")
        return self.state

    def start(self):
        if self.poll() == "waiting":
            return None
        self.request_id = uuid4().hex
        self.deadline = self.clock() + 10
        self.state = "waiting"
        return {"schema": REQUEST, "id": self.request_id, "action": "preview_only"}

    def cancel(self):
        if self.poll() == "waiting":
            self._finish("cancelled")

    def receive(self, message):
        if self.poll() != "waiting" or type(message) is not dict:
            return False
        if set(message) != {"schema", "id", "result"}:
            return False
        if any(type(value) is not str for value in message.values()):
            return False
        if message["schema"] != REPLY or message["id"] != self.request_id:
            return False
        if message["result"] not in OUTCOMES:
            return False
        self._finish(message["result"])
        return True
