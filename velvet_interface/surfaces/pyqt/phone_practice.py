# SPDX-License-Identifier: GPL-3.0-only
"""One explicit paired keypad rehearsal after two missed driver prompts."""
import time

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QPushButton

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
        self.owner = owner
        self.offered_at = None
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
        super().finish(title, detail, outcome)
        if (outcome == "unanswered" and self.court.stage == "unanswered"
                and self.second and self.scenario and self.scenario.alert_seat == "Driver"):
            if self.slot is None or not self.owner():
                self.note.setText("Phone practice unavailable. The caller guide is available.")
                return
            self.offered_at = self.clock()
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
        self.phone.setEnabled(False)
        if not self.slot.start():
            self.clear_phone()
            self.note.setText("Phone practice busy. No new request.")
            return
        self.pending = True
        self.banner.setText("PAIRED PRACTICE   •   Calling disabled")
        self.poll_phone()

    def poll_phone(self):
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
        state = self.slot.poll()
        self.note.setText(NOTES.get(state, "Phone practice unconfirmed. No call placed."))
        if state not in ("waiting", "collected"):
            self.clear_phone()

    def clear_phone(self):
        self.watch.stop()
        if self.pending:
            self.slot.cancel()
        self.pending = False
        self.offered_at = None
        self.phone.hide()

    def reset(self):
        self.clear_phone()
        super().reset()
