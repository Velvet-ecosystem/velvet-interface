# SPDX-License-Identifier: GPL-3.0-only
"""Manual, offline bench rehearsal. Silence has no incident authority."""
import math
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout,
)

from .emergency_guide import QtEmergencyGuide


class CheckInPractice(QStackedWidget):
    def __init__(self, guide, clock=time.monotonic):
        super().__init__()
        self.review = None
        self.clock = clock
        self.deadline = None
        self.addWidget(guide)
        base = guide if isinstance(guide, QtEmergencyGuide) else guide.findChild(QtEmergencyGuide)
        header = base.layout_box.takeAt(0).widget()
        row = QHBoxLayout()
        if header is base.title:
            header.hide()
        else:
            row.addWidget(header)
        self.launch = QPushButton("Practice check-in")
        self.launch.setMinimumHeight(44)
        self.launch.clicked.connect(self.open_practice)
        row.addWidget(self.launch)
        base.layout_box.insertLayout(0, row)

        panel = QFrame()
        panel.setObjectName("practice")
        panel.setStyleSheet("""
            #practice {background: #121922; border: 2px solid #ffd99a;}
            QLabel {color: #fff8ec; font: 18px sans-serif;}
            QPushButton {background: #233545; color: white; font: bold 18px sans-serif;
                         border: 2px solid #94abba; border-radius: 6px;}
            QPushButton:pressed {background: #496172;}
            QPushButton:focus {border-color: #ffd99a;}
        """)
        self.addWidget(panel)
        layout = QVBoxLayout(panel)
        self.banner = QLabel("PRACTICE   •   No call or message sent")
        self.banner.setStyleSheet("color: #ffd99a; font-weight: bold;")
        self.question = QLabel()
        self.question.setStyleSheet("font: bold 26px sans-serif;")
        self.note = QLabel()
        self.note.setWordWrap(True)
        for label in (self.banner, self.question, self.note):
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label, 1)
        self.ok = QPushButton("I’m OK")
        policy = self.ok.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.ok.setSizePolicy(policy)
        self.ok.clicked.connect(self.answer)
        self.help = QPushButton("I need help • Open caller guide")
        self.help.clicked.connect(self.end_practice)
        self.cancel = QPushButton("End practice")
        self.cancel.clicked.connect(self.end_practice)
        for button in (self.ok, self.help, self.cancel):
            button.setMinimumHeight(48)
            layout.addWidget(button, 2)
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.refresh)
        QApplication.instance().applicationStateChanged.connect(self.app_state)

    def open_practice(self):
        if self.review and self.review.show_pending():
            return
        self.begin()

    def start_check(self):
        if self.review and not self.review.record("check"):
            self.reset()
            return False
        return True

    def end_practice(self):
        active = self.review and self.review.active
        self.reset()
        if active:
            self.review.complete()

    def begin(self):
        if self.currentIndex() or not self.launch.isVisible():
            return
        if not self.start_check():
            return
        self.deadline = self.clock() + 15
        self.ok.show()
        self.setCurrentIndex(1)
        self.refresh()
        self.timer.start()

    def refresh(self):
        if self.deadline is None:
            return
        seconds = math.ceil(self.deadline - self.clock())
        if seconds <= 0:
            self.finish("No response • Status unknown",
                        "A missed check-in cannot confirm an emergency.", "unanswered")
        else:
            self.question.setText("Are you OK?   %d s" % seconds)
            self.note.setText("Choose a response or wait to practice a missed check-in.")

    def answer(self):
        self.refresh()
        if self.deadline is not None:
            self.finish("Response received", "You selected “I’m OK” in this rehearsal.", "touch")

    def finish(self, title, detail, outcome):
        self.timer.stop()
        self.deadline = None
        self.question.setText(title)
        self.note.setText(detail)
        self.ok.hide()
        if self.review and self.review.active and outcome in ("touch", "voice"):
            self.review.complete()

    def reset(self):
        if self.review:
            self.review.leave()
        self.timer.stop()
        self.deadline = None
        self.question.clear()
        self.note.clear()
        self.setCurrentIndex(0)

    def app_state(self, state):
        if state != Qt.ApplicationActive and self.currentIndex():
            self.reset()

    def hideEvent(self, event):
        self.reset()
        super().hideEvent(event)
