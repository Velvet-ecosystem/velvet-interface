# SPDX-License-Identifier: GPL-3.0-only
"""Standalone two-sided rehearsal. Deliberately absent from the widget registry."""
import sys

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from velvet_interface.emergency_handoff import Handoff, REPLY
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide

MESSAGES = {
    "idle": "Ready for rehearsal",
    "waiting": "Waiting for simulated phone",
    "unavailable": "Phone unavailable",
    "declined": "Request declined",
    "timeout": "No response",
    "cancelled": "Rehearsal cancelled",
    "dialer_preview": "Simulated dialer shown",
}


class EmergencyBench(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Temperance • Offline phone rehearsal")
        self.session = Handoff()
        self.request = None
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.setStyleSheet("EmergencyBench {background: #121922;}")
        self.banner = QLabel()
        self.banner.setAlignment(Qt.AlignCenter)
        self.banner.setStyleSheet("background: #ffd99a; color: #121922; font: bold 18px;")
        self.banner.setFixedHeight(40)
        layout.addWidget(self.banner)
        guide = QtEmergencyGuide()
        guide.call.setText("Practice only • Do not dial")
        layout.addWidget(guide, 1)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.start_button = QPushButton("Start rehearsal")
        self.start_button.clicked.connect(self.toggle)
        controls.addWidget(self.start_button)
        self.responses = {}
        for result, label in (
            ("unavailable", "No phone"),
            ("declined", "Decline"),
            ("dialer_preview", "Preview dialer"),
        ):
            button = QPushButton(label)
            controls.addWidget(button)
            self.responses[result] = button
        for button in [self.start_button, *self.responses.values()]:
            button.setFixedHeight(52)
            button.setStyleSheet("QPushButton {font: bold 16px; color: #121922; background: #edf2f5;"
                                 "border: 2px solid #596c78; border-radius: 5px;}"
                                 "QPushButton:disabled {background: #344352; color: #c1cad4;}"
                                 "QPushButton:pressed {background: #ffd99a;}")
        self.refresh()

    def toggle(self):
        if self.request is not None:
            self.session.cancel()
        else:
            self.request = self.session.start()
            for outcome, button in self.responses.items():
                reply = {"schema": REPLY, "id": self.request["id"], "result": outcome}
                button.clicked.connect(lambda checked, msg=reply: self.respond(msg))
            self.timer.start()
        self.refresh()

    def respond(self, reply):
        self.session.receive(reply)
        self.refresh()

    def refresh(self):
        state = self.session.poll()
        waiting = state == "waiting"
        if not waiting:
            self.timer.stop()
            if self.request is not None:
                for button in self.responses.values():
                    button.clicked.disconnect()
                self.request = None
        self.banner.setText("SIMULATION   /   " + MESSAGES[state] + "   /   No call placed")
        self.start_button.setText("Cancel" if waiting else "Start rehearsal")
        for button in self.responses.values():
            button.setEnabled(waiting)

    def hideEvent(self, event):
        self.session.reset()
        self.refresh()
        super().hideEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    bench = EmergencyBench()
    bench.resize(800, 480)
    bench.show()
    sys.exit(app.exec_())
