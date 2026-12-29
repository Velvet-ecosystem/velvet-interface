# SPDX-License-Identifier: GPL-3.0-only
"""Parked owner checklist. Only deliberate taps record observations."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QGridLayout, QLabel, QPushButton

from velvet_interface.emergency_commissioning import Checklist, RESULTS, STEPS


class Commissioning(QFrame):
    def __init__(self, directory, leave):
        super().__init__()
        self.setObjectName("commission")
        self.setStyleSheet("""
            #commission {background: #121922; border: 2px solid #94abba;}
            QLabel {font: 17px sans-serif; color: #f7f5ed;}
            QPushButton {font: bold 16px sans-serif; background: #233545; color: white;
                         border: 2px solid #94abba; border-radius: 6px;}
            QPushButton:checked {background: #ffd99a; color: #121922;}
            QPushButton:disabled {color: #94abba; border-color: #465a69;}
            QPushButton:focus {border-color: #ffd99a;}
        """)
        grid = QGridLayout(self)
        grid.setSpacing(4)
        self.title, self.detail, self.counts = QLabel(), QLabel(), QLabel()
        self.title.setStyleSheet("color: #ffd99a; font: bold 19px sans-serif;")
        self.detail.setWordWrap(True)
        self.counts.setStyleSheet("font: 15px sans-serif; color: #bbd9ed;")
        for i, label in enumerate((self.title, self.detail, self.counts)):
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignCenter)
            grid.addWidget(label, i, 0, 1, 4)
        grid.setRowStretch(1, 1)

        def button(name, action, row, col, span=1):
            item = QPushButton(name)
            item.setMinimumHeight(46)
            item.clicked.connect(action)
            grid.addWidget(item, row, col, 1, span)
            return item

        self.choices = {}
        for column, name in enumerate(RESULTS[1:]):
            item = button(name, lambda checked, n=name: self.record(n), 3, column)
            item.setCheckable(True)
            self.choices[name] = item
        self.previous = button("Previous", lambda: self.move(-1), 4, 0)
        self.next = button("Next", lambda: self.move(1), 4, 1)
        self.pending = button("Next open", self.next_open, 4, 2)
        self.restart = button("New run", self.confirm, 4, 3)
        self.back = button("Pause • Caller guide", leave, 5, 0, 4)
        self.confirming = False
        self.available = True
        try:
            self.book = Checklist(directory)
            self.destroyed.connect(self.book.close)
            self.render()
        except (OSError, ValueError, ImportError, AttributeError, RecursionError):
            self.failure()

    def failure(self):
        self.available = False
        self.title.setText("Checklist storage unavailable")
        self.detail.setText("Check the private directory, saved file and other open sessions. "
                            "Reopen Founder after resolving the problem.")
        self.counts.setText("Results could not be confirmed.")
        for item in self.findChildren(QPushButton):
            item.setEnabled(item is self.back)

    def render(self):
        if not self.available:
            return
        b = self.book
        name, text = STEPS[b.index]
        mode = "Session only" if b.fd is None else "Local file"
        self.title.setText(f"{b.index+1} / {len(STEPS)}   •   {name}   •   {b.results[b.index]}")
        self.detail.setText(text)
        counts = "   ".join(f"{n} {b.results.count(n)}" for n in RESULTS)
        self.counts.setText(counts)
        for name, item in self.choices.items():
            item.setChecked(b.results[b.index] == name)
            item.setEnabled(not self.confirming)
        self.previous.setEnabled(not self.confirming and b.index > 0)
        self.next.setEnabled(not self.confirming and b.index + 1 < len(STEPS))
        self.pending.setEnabled(self.confirming or b.next_open() is not None)
        self.pending.setText("Erase results" if self.confirming else "Next open")
        self.restart.setText("Keep run" if self.confirming else "New run")
        self.back.setText(f"Pause • Caller guide   /   Parked only   /   {mode}")
        if self.confirming:
            self.title.setText("Start a new commissioning run?")
            self.detail.setText("Erase all recorded outcomes and start at step one?")

    def update_book(self, index, result=None, reset=False):
        try:
            self.book.change(index, result, reset=reset)
            self.render()
        except (OSError, ValueError):
            self.failure()

    def record(self, name):
        index = self.book.index
        self.update_book(index, "Untested" if self.book.results[index] == name else name)

    def move(self, delta):
        self.update_book(self.book.index + delta)

    def next_open(self):
        if self.confirming:
            self.confirming = False
            self.update_book(0, reset=True)
        else:
            index = self.book.next_open()
            if index is not None:
                self.update_book(index)

    def confirm(self):
        self.confirming = not self.confirming
        self.render()

    def hideEvent(self, event):
        self.confirming = False
        self.render()
        super().hideEvent(event)
