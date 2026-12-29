# SPDX-License-Identifier: GPL-3.0-only
"""One explicit paired keypad rehearsal after two missed driver prompts."""
import time

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QPushButton

from velvet_interface.practice_recovery import SimulatedPhone

from .court_practice import CourtPractice

NOTES = {
    "waiting": "On the paired phone, check for practice within 10 seconds.",
    "collected": "Phone collected the request. Waiting for its practice reply.",
    "dialer_preview": "Phone reported a practice keypad. No call placed.",
    "declined": "Phone declined the rehearsal. No call placed.",
    "unavailable": "Phone reported unavailable. No call placed.",
    "timeout": "Phone did not collect the request in time. No call placed.",
    "unconfirmed": "Request collected. Phone reply unconfirmed. No call placed.",
    "revoked": "Phone approval revoked. No call placed.",
    "cancelled": "Phone rehearsal cancelled. No call placed.",
}


class PhonePractice(CourtPractice):
    def __init__(self, guide, slot, owner, model=None, audio=False, clock=time.monotonic):
        super().__init__(guide, model, audio, clock)
        self.slot = slot
        self.simulated = isinstance(slot, SimulatedPhone)
        self.started = None
        self.alternative = QPushButton("Use another phone")
        self.alternative.setMinimumHeight(48)
        self.alternative.clicked.connect(self.offline)
        self.alternative.hide()
        self.reply_row.insertWidget(0, self.alternative)
        self.owner = owner
        self.offered_at = None
        self.last_result = None
        self.pending = False
        self.phone = QPushButton("Practice on phone")
        self.phone.setMinimumHeight(48)
        self.phone.clicked.connect(self.offer)
        self.phone.hide()
        policy = self.ok.sizePolicy()
        policy.setRetainSizeWhenHidden(False)
        self.ok.setSizePolicy(policy)
        self.reply_row.insertWidget(0, self.phone)
        self.watch = QTimer(self)
        self.watch.setInterval(150)
        self.watch.timeout.connect(self.poll_phone)

    def finish(self, title, detail, outcome):
        self.clear_phone()
        self.alternative.hide()
        super().finish(title, detail, outcome)
        if (outcome == "unanswered" and self.court.stage == "unanswered"
                and self.second and self.scenario and self.scenario.alert_seat == "Driver"):
            self.alternative.show()
            if self.slot is None or not self.owner():
                self.note.setText("Phone practice unavailable. The caller guide is available.")
                return
            self.offered_at = self.clock()
            if self.simulated:
                self.phone.setText("Simulate request")
                self.note.setText("Local exercise only. No device connected.")
            else:
                self.note.setText("Optional keypad rehearsal with phone ending " + self.slot.device[-6:] + ".")
            self.phone.setEnabled(False)
            self.phone.show()
            self.watch.start()

    def eligible(self):
        return (self.offered_at is not None and self.isVisible() and self.currentIndex() == 1
                and self.court.stage == "unanswered" and self.owner())

    def offer(self):
        if (not self.eligible() or self.pending
                or not 0.6 <= self.clock() - self.offered_at < 30):
            return
        self.last_result = None
        self.phone.setEnabled(False)
        if self.review and not self.review.record("phone"):
            self.clear_phone()
            self.note.setText("Storage unavailable. No request sent. Use the manual guide.")
            return
        try:
            accepted = self.slot.start()
        except (OSError, RuntimeError):
            self.pending = True
            self.link_failed()
            return
        if not accepted:
            self.clear_phone()
            self.note.setText("Phone practice busy. No new request.")
            return
        self.pending = True
        self.started = self.clock()
        self.banner.setText("SIMULATION   •   No device connected" if self.simulated else
                            "PAIRED PRACTICE   •   Calling disabled")
        self.poll_phone()

    def offline(self):
        if (self.currentIndex() != 1 or self.court.stage != "unanswered"
                or not self.alternative.isVisible()):
            return
        self.clear_phone()
        self.alternative.hide()
        self.banner.setText("OFFLINE PRACTICE   •   No call placed")
        self.question.setText("Rehearse with another phone")
        self.note.setText("Ask a helper to use their phone. Practice describing the location "
                          "and what happened. Do not dial during practice.")
        self.help.setText("Open caller guide • Manual assistance")

    def link_failed(self):
        self.clear_phone()
        self.note.setText("Phone link unavailable. Result unconfirmed. No call placed.")

    def poll_phone(self):
        if self.offered_at is None:
            return
        if not self.eligible():
            self.clear_phone()
            if self.currentIndex() == 1 and self.court.stage == "unanswered":
                self.note.setText("Phone practice closed. No call placed.")
            return
        if not self.pending:
            elapsed = self.clock() - self.offered_at
            if not 0 <= elapsed < 30:
                self.clear_phone()
                self.note.setText("Phone practice option expired. Nothing sent.")
            else:
                self.phone.setEnabled(elapsed >= 0.6)
            return
        try:
            state = self.slot.poll()
        except (OSError, RuntimeError):
            self.link_failed()
            return
        if (type(state) is not str or state not in NOTES or
                (state in ("waiting", "collected") and not 0 <= self.clock() - self.started < 10)):
            self.link_failed()
            return
        if self.simulated and state == "waiting":
            self.note.setText("Simulating a phone request. No network traffic.")
        else:
            self.note.setText(NOTES[state])
        if state not in ("waiting", "collected"):
            if not self.simulated:
                self.last_result = (state, self.started)
            self.clear_phone()

    def clear_phone(self):
        self.watch.stop()
        if self.pending:
            try:
                self.slot.cancel()
            except (OSError, RuntimeError):
                # The remote side may have collected a preview. Do not offer again.
                self.slot = None
        self.started = None
        self.pending = False
        self.offered_at = None
        self.phone.hide()

    def reset(self):
        self.alternative.hide()
        self.clear_phone()
        super().reset()
