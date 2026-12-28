# SPDX-License-Identifier: GPL-3.0-only
"""Owner-only, local emergency contact review."""
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout,
)

from velvet_interface.emergency_contact import ContactDraft, MESSAGES
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide

NOTES = {
    "blocked": "Contact unavailable or approval removed.",
    "gps_changed": "GPS changed or unavailable. Review again.",
    "expired": "Draft expired.",
    "unconfirmed": "Practice • Delivery unconfirmed",
    "delivered": "Practice • Simulated delivery",
    "failed": "Practice • Simulated failure",
}


class ContactGuide(QStackedWidget):
    def __init__(self, path, snapshot, roads, owner):
        super().__init__()
        self.draft = ContactDraft(path, snapshot, owner)
        self.guide = QtEmergencyGuide(snapshot, roads)
        self.addWidget(self.guide)
        self.launch = QPushButton("Contact draft")
        self.launch.clicked.connect(self.open_contacts)
        layout = self.guide.layout_box
        tools = QHBoxLayout()
        index = (layout.indexOf(self.guide.reveal) if self.guide.reveal is not None
                 else self.guide.button_row - 1)
        existing = layout.takeAt(index).widget()
        if self.guide.reveal is None:
            existing.hide()
        else:
            tools.addWidget(existing)
        self.launch.setMinimumHeight(44)
        tools.addWidget(self.launch)
        layout.insertLayout(index, tools, 1)
        panel = QFrame()
        panel.setObjectName("draft")
        panel.setStyleSheet("""
            #draft { background: #121922; border: 2px solid #e87970; }
            QLabel { color: #f7f5ed; font-size: 19px; }
            QPushButton { background: #233545; color: white; font: bold 17px;
                          border: 2px solid #94abba; border-radius: 6px; }
            QPushButton:pressed { background: #496172; }
        """)
        self.addWidget(panel)
        layout = QVBoxLayout(panel)
        self.heading = QLabel("LOCAL DRAFT   •   Nothing sent")
        self.heading.setAlignment(Qt.AlignCenter)
        self.heading.setStyleSheet("color: #ffd99a; font-weight: bold;")
        layout.addWidget(self.heading)
        self.message = QLabel()
        self.message.setAlignment(Qt.AlignCenter)
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message, 2)
        self.options = QGridLayout()
        layout.addLayout(self.options, 3)
        back = QPushButton("Clear and return to emergency guide")
        back.clicked.connect(self.close_contacts)
        back.setMinimumHeight(44)
        layout.addWidget(back)
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh)

    def _page(self, message, choices=()):
        self.message.setText(message)
        while self.options.count():
            button = self.options.takeAt(0).widget()
            button.setEnabled(False)
            button.hide()
            button.setText("")
            button.deleteLater()
        for i, (text, callback) in enumerate(choices):
            button = QPushButton(text)
            button.setMinimumHeight(42)
            button.clicked.connect(lambda checked, fn=callback: fn())
            self.options.addWidget(button, i // 2, i % 2)

    def open_contacts(self):
        if not self.draft.owner():
            self.close_contacts()
            return
        self.draft.clear()
        self.setCurrentIndex(1)
        contacts = self.draft.contacts()
        self.aliases = contacts
        self.deadline = self.draft.clock() + 60
        self.timer.start()
        if not contacts:
            self._page("No approved contacts available.")
            return
        self._page("Choose one approved contact", [
            (alias, lambda k=key, a=alias: self._subject(k, a))
            for key, alias in contacts.items()
        ])

    def _subject(self, key, alias):
        self._page("Who needs help?", [
            (who, lambda w=who: self._location(key, alias, w)) for who in MESSAGES
        ])

    def _location(self, key, alias, who):
        def review(include):
            self.draft.review(key, alias, who, include)
            if self.draft.state == "review":
                self._page("To " + alias + "\n" + self.draft.text,
                           [("Practice delivery", self._practice), ("Start over", self.open_contacts)])
            else:
                self._notice()
        if self.draft.snapshot is None:
            review(False)
        else:
            self._page("Include current GPS coordinates in this draft?",
                       [("Without GPS", lambda: review(False)),
                        ("Include GPS", lambda: review(True))])

    def _practice(self):
        ticket = self.draft.practice()
        if not ticket:
            self._notice()
            return
        def result(value):
            self.draft.simulate(ticket, value)
            self._notice()
        self._page("Practice only • Waiting for a simulated receipt",
                   [("Simulate delivery", lambda: result("delivered")),
                    ("Simulate failure", lambda: result("failed"))])

    def _notice(self):
        self._page(NOTES.get(self.draft.state, "Draft cleared."),
                   [("Start over", self.open_contacts)])

    def refresh(self):
        if (not self.draft.owner() or self.draft.clock() >= self.deadline
                or self.draft.contacts() != self.aliases):
            self.close_contacts()
            return
        previous = self.draft.state
        if self.draft.poll() != previous:
            self._notice()

    def close_contacts(self):
        self.timer.stop()
        self.draft.clear()
        self.aliases = {}
        self._page("")
        self.setCurrentIndex(0)

    def hideEvent(self, event):
        self.close_contacts()
        super().hideEvent(event)
