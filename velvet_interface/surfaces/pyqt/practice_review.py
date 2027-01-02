# SPDX-License-Identifier: GPL-3.0-only
"""Review interruptions without recreating a session or any action."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from velvet_interface.practice_continuity import PracticeMarker


class PracticeReview(QFrame):
    def __init__(self, panel, directory):
        super().__init__()
        self.panel = panel
        self.original = panel.launch.text()
        self.marker = None
        self.active = False
        panel.addWidget(self)
        self.setObjectName("interruption")
        self.setStyleSheet("""
            #interruption {background: #121922; border: 2px solid #ffd99a;}
            QLabel {color: #fff8ec; font: 18px sans-serif;}
            QPushButton {background: #233545; color: white; font: bold 17px sans-serif;
                         border: 2px solid #94abba; border-radius: 6px;}
        """)
        layout = QVBoxLayout(self)
        title = QLabel("PRACTICE   •   Interrupted session")
        title.setStyleSheet("color: #ffd99a; font-weight: bold;")
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        for label in (title, self.detail):
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label)
        self.dismiss = QPushButton("Clear notice and return to guide")
        self.dismiss.clicked.connect(self.acknowledge)
        self.back = QPushButton("Keep notice and open caller guide")
        self.back.clicked.connect(panel.reset)
        for button in (self.dismiss, self.back):
            button.setMinimumHeight(48)
            layout.addWidget(button)
        try:
            self.marker = PracticeMarker(directory)
            self.destroyed.connect(self.marker.close)
            self.update_button()
        except (OSError, ValueError, ImportError, AttributeError):
            self.disable()

    def disable(self):
        self.active = False
        self.panel.launch.setText("Practice storage unavailable")
        self.panel.launch.setEnabled(False)

    def update_button(self):
        self.panel.launch.setText("Review interruption" if self.marker.state else self.original)

    def show_pending(self):
        if not self.panel.launch.isEnabled():
            return True
        if self.marker.state is None:
            return False
        message = {
            "check": "A check-in was left open. Occupant status is unknown.",
            "phone": "A phone preview may have been collected. Its outcome is unknown.",
            "unknown": "The previous practice marker is unreadable. Its outcome is unknown.",
        }[self.marker.state]
        self.detail.setText(message + " Nothing was restarted or resent. "
                            "Clear the notice before starting a new exercise.")
        self.panel.setCurrentWidget(self)
        return True

    def record(self, stage):
        if not self.panel.launch.isEnabled():
            return False
        try:
            self.marker.save(stage)
            self.active = True
            return True
        except (OSError, ValueError):
            self.disable()
            return False

    def acknowledge(self):
        if self.panel.currentWidget() is self:
            self.complete()
            self.panel.reset()

    def complete(self):
        try:
            self.marker.clear()
            self.active = False
            self.update_button()
        except (OSError, ValueError):
            self.disable()

    def leave(self):
        self.active = False
        if self.panel.launch.isEnabled():
            self.update_button()
