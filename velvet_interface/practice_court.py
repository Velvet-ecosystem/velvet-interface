# SPDX-License-Identifier: GPL-3.0-only
"""Ephemeral role coordination for one Founder exercise. No Runtime transport."""
from typing import NamedTuple


class Report(NamedTuple):
    temperance: str
    sarah: str
    charlotte: str = "Controls disabled"


class PracticeCourt:
    """Consume only ordered local exercise events and produce display text."""

    def __init__(self):
        self.stage = "idle"
        self.report = None

    def step(self, event):
        if event == "clear":
            self.stage, self.report = "idle", None
            return
        if self.stage == "idle" and event in ("manual", "driver", "passenger"):
            self.stage = event
            self.report = Report(event.capitalize() + " check", "Practice only")
        elif self.stage in ("driver", "passenger") and event == "repeat":
            self.stage = "repeat"
            self.report = Report("Second check", "First unanswered")
        elif self.stage in ("manual", "driver", "passenger", "repeat"):
            if event == "touch":
                self.report = Report("Touch reply", "Check ended")
            elif event == "voice":
                self.report = Report("Voice reply", "Speaker unknown")
            elif event == "assist":
                self.report = Report("Passenger assisting", "Status unknown")
            elif event == "interrupted" and self.stage in ("driver", "passenger"):
                self.report = Report("Check interrupted", "No escalation")
            elif event == "unanswered" and self.stage in ("manual", "repeat"):
                count = "Two unanswered" if self.stage == "repeat" else "One unanswered"
                self.report = Report(count, "Manual review only")
            else:
                return
            self.stage = event
        elif self.stage in ("unanswered", "interrupted") and event == "assist":
            self.stage = "assist"
            self.report = Report("Passenger assisting", "Status unknown")
