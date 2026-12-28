# SPDX-License-Identifier: GPL-3.0-only
"""Manual, temporary display of a selected offline responder card."""
import time

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScroller,
    QStackedWidget, QTextEdit, QVBoxLayout,
)


class Result(QObject):
    finished = pyqtSignal(int, object)


class Unlock(QRunnable):
    def __init__(self, root, slot, password, serial, result):
        super().__init__()
        self.root, self.slot, self.password = root, slot, password
        self.serial, self.result = serial, result

    def run(self):
        try:
            from velvet_interface.medical_profile import Vault
            value = Vault(self.root, self.slot).unlock(self.password)
        except Exception:
            value = None
        self.password = None
        self.result.finished.emit(self.serial, value)


class MedicalGuide(QStackedWidget):
    def __init__(self, guide, root, owner, clock=time.monotonic):
        super().__init__()
        self.root, self.owner, self.clock = root, owner, clock
        self.serial = 0
        self.preview = None
        self.busy = False
        self.result = Result()
        self.result.finished.connect(self._unlocked)
        self.addWidget(guide)
        base = getattr(guide, "guide", guide)
        self.launch = QPushButton("Temperance  •  Medical card")
        self.launch.setMinimumHeight(40)
        self.launch.clicked.connect(self.begin)
        base.layout_box.replaceWidget(base.title, self.launch)
        base.title.hide()
        panel = QFrame()
        panel.setObjectName("card")
        panel.setStyleSheet("""
            #card {background: #121922; border: 2px solid #e87970;}
            QLabel, QTextEdit {color: #f7f5ed; background: #121922; font: 18px sans-serif;}
            QPushButton, QComboBox, QLineEdit {background: #233545; color: white;
                font: bold 16px sans-serif; padding: 6px; border: 2px solid #94abba;}
            QPushButton:pressed {background: #496172;}
            QPushButton:disabled {color: #94abba;}
        """)
        self.addWidget(panel)
        layout = QVBoxLayout(panel)
        self.heading = QLabel()
        self.heading.setTextFormat(Qt.PlainText)
        self.heading.setAlignment(Qt.AlignCenter)
        self.heading.setStyleSheet("color: #ffd99a; font-weight: bold;")
        layout.addWidget(self.heading)
        self.body = QTextEdit()
        self.body.setReadOnly(True)
        self.body.setTextInteractionFlags(Qt.NoTextInteraction)
        self.body.setContextMenuPolicy(Qt.NoContextMenu)
        self.body.setUndoRedoEnabled(False)
        self.body.setAcceptRichText(False)
        QScroller.grabGesture(self.body.viewport(), QScroller.TouchGesture)
        layout.addWidget(self.body)
        self.slot = QComboBox()
        self.slot.addItems(["Profile %d" % n for n in range(1, 7)])
        self.secret = QLineEdit()
        self.secret.setMaxLength(256)
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setPlaceholderText("Profile passphrase")
        self.secret.setContextMenuPolicy(Qt.NoContextMenu)
        self.secret.setInputMethodHints(Qt.ImhHiddenText | Qt.ImhNoPredictiveText | Qt.ImhSensitiveData)
        fields = QHBoxLayout()
        fields.addWidget(self.slot)
        fields.addWidget(self.secret, 1)
        layout.addLayout(fields)
        self.confirm = QPushButton()
        self.confirm.clicked.connect(self.advance)
        self.back = QPushButton("Clear and return to emergency guide")
        self.back.clicked.connect(self.clear)
        for button in (self.confirm, self.back):
            button.setMinimumHeight(44)
            layout.addWidget(button)
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.check_access)
        QApplication.instance().applicationStateChanged.connect(self._app_state)

    def _app_state(self, state):
        if state != Qt.ApplicationActive and self.currentIndex() == 1:
            self.clear()

    def begin(self):
        if not self.owner() or self.busy:
            return
        self.clear()
        self.heading.setText("Private medical profile • Owner review")
        self.body.setPlainText("Choose the correct profile. Unlock to check which fields may be shown.")
        self.slot.show()
        self.secret.show()
        self.confirm.setText("Unlock for review")
        self.confirm.show()
        self.confirm.setEnabled(True)
        self.setCurrentIndex(1)
        self.deadline = self.clock() + 60
        self.timer.start()
        self.secret.setFocus()

    def check_access(self):
        try:
            if (self.currentIndex() != 1 or not self.owner() or self.clock() >= self.deadline
                    or (self.preview is not None and not self.preview.current())):
                self.clear()
                return False
        except Exception:
            self.clear()
            return False
        if self.preview is not None and not self.confirm.isVisible():
            remaining = max(0, int(self.deadline - self.clock() + .999))
            self.heading.setText("Responder card • Selected fields • %d s" % remaining)
        return True

    def advance(self):
        if self.busy or not self.check_access():
            return
        if self.preview is None:
            self.busy = True
            self.confirm.setEnabled(False)
            self.slot.hide()
            self.secret.hide()
            self.body.setPlainText("Checking profile…")
            job = Unlock(self.root, self.slot.currentIndex()+1, self.secret.text(),
                         self.serial, self.result)
            self.secret.clear()
            QThreadPool.globalInstance().start(job)
            return
        try:
            content = self.preview.reveal()
        except Exception:
            self.clear()
            return
        self.heading.setText("Responder card • Selected fields • 60 s")
        self.body.setPlainText(content)
        self.confirm.hide()
        self.deadline = self.clock() + 60

    def _unlocked(self, serial, preview):
        self.busy = False
        if serial != self.serial or not self.check_access():
            return
        if preview is None:
            self.body.setPlainText("Card unavailable. Check authorization, review date and passphrase.")
            self.confirm.hide()
            return
        self.preview = preview
        self.heading.setText("Confirm the person before showing this screen")
        self.body.setPlainText("Private label: " + preview.label +
                               "\n\nFields to display: " + ", ".join(preview.fields) +
                               "\n\nAnyone nearby can read the card for 60 seconds.")
        self.confirm.setText("Correct person • Show approved fields")
        self.confirm.setEnabled(True)
        self.deadline = self.clock() + 30

    def clear(self):
        self.serial += 1
        self.timer.stop()
        self.preview = None
        self.slot.setCurrentIndex(0)
        self.secret.clear()
        self.body.clear()
        self.heading.clear()
        self.setCurrentIndex(0)

    def hideEvent(self, event):
        self.clear()
        super().hideEvent(event)
