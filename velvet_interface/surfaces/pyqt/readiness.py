# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in diagnostics on the owner caller guide."""
import shutil

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
)

from velvet_interface.emergency_readiness import checks
from .emergency_guide import QtEmergencyGuide

ROWS = ("GPS", "Microphone", "Spoken prompts", "Voice replies",
        "Paired phone", "Continuity", "Caller guide")


class ReadinessGuide(QStackedWidget):
    def __init__(self, widget, args):
        super().__init__()
        self.args = args
        self.guide = widget if widget is not None else QtEmergencyGuide()
        self.addWidget(self.guide)
        base = (self.guide if isinstance(self.guide, QtEmergencyGuide)
                else self.guide.findChild(QtEmergencyGuide))
        header = base.layout_box.itemAt(0).layout()
        if header is None:
            existing = base.layout_box.takeAt(0).widget()
            header = QHBoxLayout()
            header.addWidget(existing)
            base.layout_box.insertLayout(0, header)
        self.open_checks = QPushButton("Checks")
        self.open_checks.setAccessibleName("Emergency readiness checks")
        self.open_checks.setMinimumHeight(44)
        self.open_checks.clicked.connect(self.open)
        header.addWidget(self.open_checks)
        page = QFrame()
        self.addWidget(page)
        page.setObjectName("checks")
        page.setStyleSheet("""
            #checks {background: #121922; border: 2px solid #94abba;}
            QLabel {color: #f7f5ed; font: 17px sans-serif; padding: 1px 6px;}
            QPushButton {background: #233545; color: white; border: 2px solid #94abba;
                         font: bold 17px sans-serif; border-radius: 5px;}
            QPushButton:focus {border-color: #ffd99a;}
        """)
        layout = QGridLayout(page)
        layout.setVerticalSpacing(2)
        layout.setColumnStretch(1, 2)
        title = QLabel("Emergency checks   •   Read only")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #ffd99a; font-weight: bold;")
        layout.addWidget(title, 0, 0, 1, 2)
        self.values = []
        for index, name in enumerate(ROWS, 1):
            value = QLabel()
            value.setTextFormat(Qt.PlainText)
            value.setAccessibleName(name)
            value.setStyleSheet("background: #203343;")
            layout.addWidget(QLabel(name), index, 0)
            layout.addWidget(value, index, 1)
            self.values.append(value)
        self.back = QPushButton("Return to caller guide")
        self.back.setMinimumHeight(48)
        self.back.clicked.connect(self.close_checks)
        self.start = QPushButton("Bench checklist")
        self.start.setMinimumHeight(48)
        self.start.clicked.connect(self.open_checklist)
        actions = QHBoxLayout()
        actions.addWidget(self.start)
        actions.addWidget(self.back)
        layout.addLayout(actions, len(ROWS) + 1, 0, 1, 2)
        self.checklist = None
        self.timer = QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.refresh)
        QApplication.instance().applicationStateChanged.connect(self.app_state)

    def open(self):
        if self.currentIndex() or not self.open_checks.isVisible():
            return
        self.setCurrentIndex(1)
        self.refresh()
        self.timer.start()

    def open_checklist(self):
        if self.currentIndex() != 1:
            return
        self.timer.stop()
        for label in self.values:
            label.clear()
        if self.checklist is None:
            from .commissioning import Commissioning

            self.checklist = Commissioning(self.args.emergency_commissioning, self.close_checks)
            self.addWidget(self.checklist)
        self.setCurrentWidget(self.checklist)

    def refresh(self):
        if self.currentIndex() != 1 or not self.isVisible():
            return
        engine = shutil.which("espeak-ng") or shutil.which("espeak")
        for label, status in zip(self.values, checks(self.guide, self.args, engine)):
            label.setText(status)

    def close_checks(self):
        self.timer.stop()
        for label in self.values:
            label.clear()
        self.setCurrentIndex(0)

    def app_state(self, state):
        if state != Qt.ApplicationActive and self.currentIndex():
            self.close_checks()

    def hideEvent(self, event):
        self.close_checks()
        super().hideEvent(event)
