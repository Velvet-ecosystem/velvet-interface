# SPDX-License-Identifier: GPL-3.0-only
"""Show Medic, Sentinel and Charioteer decisions inside a practice prompt."""
import time

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLabel

from velvet_interface.practice_court import PracticeCourt
from .audio_practice import AudioPractice


class CourtPractice(AudioPractice):
    def __init__(self, guide, model=None, audio=False, clock=time.monotonic):
        super().__init__(guide, model, clock)
        self.audio_enabled = audio or model is not None
        self.court = PracticeCourt()
        self.roles = []
        row = QHBoxLayout()
        for name in ("Temperance", "Sarah", "Charlotte"):
            label = QLabel()
            label.setAlignment(Qt.AlignCenter)
            label.setStyleSheet("background: #203343; color: #fff8ec; font: 15px sans-serif;")
            label.setMinimumHeight(44)
            row.addWidget(label, 1)
            self.roles.append((name, label))
        layout = self.widget(1).layout()
        layout.setSpacing(3)
        layout.insertLayout(3, row)
        self.note.setStyleSheet("font: 16px sans-serif;")

    def update_roles(self, event):
        self.court.step(event)
        for index, (name, label) in enumerate(self.roles):
            if self.court.report is None:
                label.clear()
            else:
                label.setText(name + "\n" + self.court.report[index])

    def speak(self, text):
        if self.audio_enabled:
            super().speak(text)

    def select(self, sample):
        picker = self.currentIndex() == 2
        super().select(sample)
        if picker and self.currentIndex() == 1:
            self.update_roles(sample.alert_seat.lower() if sample else "manual")

    def refresh(self):
        previous = self.second
        super().refresh()
        if self.second and not previous:
            self.update_roles("repeat")

    def finish(self, title, detail, outcome):
        self.update_roles(outcome)
        super().finish(title, detail, outcome)

    def reset(self):
        self.update_roles("clear")
        super().reset()
