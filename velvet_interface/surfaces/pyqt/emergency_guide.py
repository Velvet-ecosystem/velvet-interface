# SPDX-License-Identifier: GPL-3.0-only
"""Local prompts only. No communications, vehicle access or incident history."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

DEFAULT = "Tell the operator what happened."
GUIDES = {
    "Ambulance": "Describe symptoms and how many people need help.",
    "Fire": "Describe what is burning and anyone trapped.",
    "Police": "Describe the danger and who is involved.",
}


class QtEmergencyGuide(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("temperance")
        self.layout_box = QVBoxLayout(self)
        self.title = self._line("TEMPERANCE   /   EMERGENCY GUIDE")
        self.call = self._line("Call 9-1-1 on your phone")
        self.status = self._line("Founder cannot call or send your location.")
        self.location = self._line("Give your town, road and nearest landmark.")
        self._line("Choose a prompt below")
        row = QHBoxLayout()
        self.layout_box.addLayout(row, 2)
        self.buttons = {}
        for service in GUIDES:
            button = QPushButton(service)
            button.setAccessibleName(service + " caller prompts")
            button.setCheckable(True)
            button.clicked.connect(lambda checked, name=service: self._choose(name, checked))
            row.addWidget(button, 1)
            self.buttons[service] = button
        self.prompt = self._line(DEFAULT)
        self._line("Stay on the line and follow the operator’s instructions.")

    def _line(self, text):
        label = QLabel(text)
        label.setAlignment(Qt.AlignCenter)
        label.setTextFormat(Qt.PlainText)
        self.layout_box.addWidget(label, 1)
        return label

    def _choose(self, service, checked):
        for name, button in self.buttons.items():
            button.setChecked(checked and name == service)
        self.prompt.setText(GUIDES[service] if checked else DEFAULT)

    def hideEvent(self, event):
        # Founder caches rooms. Drop the selection before the next visit.
        self._choose(None, False)
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        unit = max(8, min(self.width() // 32, self.height() // 17))
        self.layout_box.setContentsMargins(unit, unit // 2, unit, unit // 2)
        self.layout_box.setSpacing(0)
        self.setStyleSheet("""
            QFrame#temperance { background: #121922; border: 2px solid #e87970; }
            QLabel { color: #f7f5ed; font-size: %dpx; }
            QPushButton { background: #233545; color: white; font: bold %dpx;
                          border: 2px solid #94abba; border-radius: 5px; }
            QPushButton:checked { background: #ffd99a; color: #121922; }
            QPushButton:focus { border: 3px solid white; }
        """ % (unit, unit))
        self.call.setStyleSheet("color: #ff9b91; font: bold %dpx;" % (unit * 1.65))
        self.title.setStyleSheet("color: #afc6d7; font-size: %dpx;" % (unit * .8))
        self.prompt.setStyleSheet("color: #ffd99a;")
        for button in self.buttons.values():
            button.setFixedHeight(self.height() // 6)
