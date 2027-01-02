# SPDX-License-Identifier: GPL-3.0-only
"""Local fixtures only. No sensor subscriptions or incident output."""
import math
import time
from typing import NamedTuple

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QGridLayout, QLabel, QPushButton

from .check_in import CheckInPractice


class Scenario(NamedTuple):
    title: str
    occupied_seat: str
    alert_seat: str
    presence_age: int = 0
    alert_age: int = 0

    def rejection(self):
        if not (0 <= self.presence_age < 5 and 0 <= self.alert_age < 5):
            return "Reading expired • No check-in started"
        if not self.occupied_seat:
            return "Seat empty • No check-in started"
        if self.occupied_seat != self.alert_seat:
            return "Seat mismatch • No check-in started"
        return ""


SCENARIOS = (
    Scenario("Driver alert", "Driver", "Driver"),
    Scenario("Passenger alert", "Passenger", "Passenger"),
    Scenario("Stale reading", "Driver", "Driver", presence_age=6),
    Scenario("Conflicting seats", "Passenger", "Driver"),
    Scenario("Empty seat", "", "Passenger"),
)


class SensorPractice(CheckInPractice):
    def __init__(self, guide, clock=time.monotonic):
        super().__init__(guide, clock)
        self.scenario = None
        self.second = False
        self.launch.setText("Practice scenarios")
        panel = QFrame()
        panel.setObjectName("scenarios")
        panel.setStyleSheet("""
            #scenarios {background: #121922; border: 2px solid #ffd99a;}
            QLabel {color: #ffd99a; font: bold 17px sans-serif;}
            QPushButton {background: #233545; color: white; font: bold 17px sans-serif;
                         border: 2px solid #94abba; border-radius: 6px;}
            QPushButton:pressed {background: #496172;}
            QPushButton:focus {border-color: #ffd99a;}
        """)
        self.addWidget(panel)
        layout = QGridLayout(panel)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status, 0, 0, 1, 2)
        self.options = []
        for i, sample in enumerate((*SCENARIOS, None)):
            button = QPushButton(sample.title if sample else "Manual check-in")
            button.setMinimumHeight(48)
            button.clicked.connect(lambda checked, s=sample: self.select(s))
            layout.addWidget(button, 1 + i // 2, i % 2)
            self.options.append(button)
        back = QPushButton("Return to caller guide")
        back.setMinimumHeight(48)
        back.clicked.connect(self.reset)
        layout.addWidget(back, 4, 0, 1, 2)

    def begin(self):
        if self.currentIndex() == 0 and self.launch.isVisible():
            self.status.setText("SIMULATION   •   Choose a practice scenario")
            self.setCurrentIndex(2)

    def select(self, sample):
        if self.currentIndex() != 2 or not self.isVisible():
            return
        if sample and sample.rejection():
            self.status.setText("SIMULATION   •   " + sample.rejection())
            return
        if not self.start_check():
            return
        self.scenario = sample
        self.deadline = self.clock() + 15
        self.ok.setEnabled(False)
        self.ok.show()
        self.setCurrentIndex(1)
        self.refresh()
        self.timer.start()

    def refresh(self):
        if self.deadline is not None and self.clock() >= self.deadline - 14.5:
            self.ok.setEnabled(True)
        if self.scenario is None or self.deadline is None:
            return super().refresh()
        remaining = math.ceil(self.deadline - self.clock())
        if remaining <= 0:
            if self.second:
                self.finish("No response • Status unknown",
                            "Both prompts expired. Open the caller guide for manual help.", "unanswered")
                return
            if remaining <= -15:
                self.finish("Practice interrupted", "Second prompt missed. Status unknown.", "interrupted")
                return
            self.second = True
            self.deadline += 15
            remaining += 15
        seat = self.scenario.alert_seat
        if self.second:
            self.question.setText("Please respond   •   %d s" % remaining)
            self.note.setText("%s • First check unanswered. This is the final prompt." % seat)
        else:
            self.question.setText("Are you OK?   %d s" % remaining)
            self.note.setText("%s • Simulated seat presence and wearable alert." % seat)

    def answer(self):
        if self.ok.isEnabled():
            super().answer()

    def reset(self):
        self.scenario = None
        self.second = False
        self.status.clear()
        super().reset()
