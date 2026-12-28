# SPDX-License-Identifier: GPL-3.0-only
"""Local phone failure fixtures. No registry, credentials or network access."""
import time


class SimulatedPhone:
    device = "simulation"

    def __init__(self, failure, clock=time.monotonic):
        if failure not in ("no-pickup", "reply-lost"):
            raise ValueError("Unknown phone failure")
        self.failure = failure
        self.clock = clock
        self.started = None
        self.state = "idle"

    def start(self):
        if self.poll() in ("waiting", "collected"):
            return False
        self.started = self.clock()
        self.state = "waiting"
        return True

    def poll(self):
        if self.state in ("waiting", "collected"):
            age = self.clock() - self.started
            if not 0 <= age < 10:
                self.state = "unconfirmed" if self.failure == "reply-lost" else "timeout"
            elif age >= 1 and self.failure == "reply-lost":
                self.state = "collected"
        return self.state

    def cancel(self):
        if self.poll() in ("waiting", "collected"):
            self.state = "cancelled"
