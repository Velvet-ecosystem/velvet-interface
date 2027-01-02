# SPDX-License-Identifier: GPL-3.0-only
"""Manual assistance for a known occupant who cannot operate Founder."""
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton

from velvet_interface.helper_card import HelperCard, SEATS
from velvet_interface.surfaces.pyqt.medical_card import MedicalGuide


class HelperGuide(MedicalGuide):
    def __init__(self, guide, root, owner, clock=time.monotonic):
        super().__init__(guide, root, owner, clock)
        self.helper = HelperCard(clock)
        self.stage = "owner"
        self.seat = QComboBox()
        self.seat.addItems(["Select seat"] + list(SEATS))
        self.identity = QLineEdit()
        self.identity.setMaxLength(32)
        self.identity.setPlaceholderText("Exact profile label")
        self.identity.setEchoMode(QLineEdit.Password)
        self.identity.setInputMethodHints(Qt.ImhHiddenText | Qt.ImhNoPredictiveText | Qt.ImhSensitiveData)
        self.identity.setContextMenuPolicy(Qt.NoContextMenu)
        self.delegate = QPushButton("Set up helper")
        self.delegate.clicked.connect(self.prepare)
        self.revoke = QPushButton("Revoke helper access")
        self.revoke.clicked.connect(self.revoke_access)
        row = QHBoxLayout()
        self.extra = (self.seat, self.identity, self.delegate, self.revoke)
        for widget in self.extra:
            row.addWidget(widget)
            widget.hide()
        self.widget(1).layout().insertLayout(3, row)
        self.watch = QTimer(self)
        self.watch.setInterval(5000)
        self.watch.timeout.connect(self._watch)

    def _watch(self):
        if not self.helper.current():
            self.revoke_access()

    def revoke_access(self):
        self.helper.cancel()
        self.watch.stop()
        self.launch.setText("Temperance  •  Medical card")
        self.clear()

    def begin(self):
        if not self.helper.current():
            self.revoke_access()
            super().begin()
            return
        self.stage = "identify"
        self.heading.setText("Helper access • Confirm the occupant")
        self.body.setPlainText("Only continue if you personally recognize the occupant. "
                               "Enter the helper code, occupied seat and private label. "
                               "If unsure, return to the caller guide.")
        self.slot.hide()
        self.secret.setPlaceholderText("One-time helper code")
        self.secret.show()
        self.seat.show()
        self.identity.show()
        self.revoke.show()
        self.confirm.setText("Check helper details")
        self.confirm.setEnabled(True)
        self.confirm.show()
        self.setCurrentIndex(1)
        self.deadline = self.clock() + 60
        self.timer.start()
        self.secret.setFocus()

    def _unlocked(self, serial, preview):
        super()._unlocked(serial, preview)
        if serial == self.serial and self.preview is not None:
            self.delegate.show()

    def prepare(self):
        if self.preview is None or not self.check_access():
            return
        self.stage = "prepare"
        self.delegate.hide()
        self.seat.show()
        self.heading.setText("Delegate one display • Up to two hours")
        self.body.setPlainText(self.preview.label + "\n" + ", ".join(self.preview.fields) +
                               "\nAuthorize a trusted helper to show these fields during an "
                               "emergency. Anyone with the code, seat and label could use it.")
        self.confirm.setText("Authorize helper for selected seat")
        self.deadline = self.clock() + 30

    def advance(self):
        if self.stage == "owner":
            self.delegate.hide()
            return super().advance()
        if not self.check_access():
            return
        if self.stage == "prepare":
            if not self.seat.currentIndex():
                return
            try:
                code = self.helper.arm(self.preview, self.seat.currentText())
            except Exception:
                self.revoke_access()
                return
            self.preview = None
            self.stage = "code"
            self.seat.hide()
            self.heading.setText("Give these details privately to your trusted helper")
            self.body.setPlainText("Code  " + code + "\nSeat  " + self.helper.seat +
                                   "\nLabel  " + self.helper.label +
                                   "\nOne display. Revoke if the occupant changes.")
            self.confirm.setText("Hide details and return")
            self.revoke.show()
            self.launch.setText("Temperance  •  Helper access")
            self.watch.start()
            self.deadline = self.clock() + 30
        elif self.stage == "code":
            self.clear()
        elif self.stage == "identify":
            ok = self.helper.identify(self.secret.text(), self.seat.currentText(), self.identity.text())
            self.secret.clear()
            self.identity.clear()
            if not ok:
                if self.helper.state == "closed":
                    self.revoke_access()
                else:
                    self.body.setPlainText("Details did not match. If unsure, return to the guide.")
                return
            self.stage = "identified"
            for widget in (self.secret, self.identity, self.seat, self.revoke):
                widget.hide()
            self.heading.setText("Manual emergency confirmation")
            self.body.setPlainText("I recognize the person in this seat: " + self.helper.seat +
                                   ". They need assistance. I will show the approved card "
                                   "to the person helping them.")
            self.confirm.setText("Confirm emergency and show card")
            self.back.setText("Cancel emergency and revoke access")
            self.deadline = self.clock() + 30
            self.confirm_after = self.clock() + 1
            self.confirm.setEnabled(False)
        elif self.stage == "identified":
            if self.clock() < self.confirm_after:
                return
            text = self.helper.display(True)
            if not text:
                self.revoke_access()
                return
            self.stage = "display"
            self.body.setPlainText(text)
            self.heading.setText("Responder card • Selected fields • 60 s")
            self.confirm.hide()
            self.back.setText("Clear and return to emergency guide")
            self.deadline = self.clock() + 60

    def check_access(self):
        if self.stage in ("owner", "prepare", "code"):
            return super().check_access()
        if self.clock() >= self.deadline or not self.helper.current():
            self.clear()
            return False
        if self.stage == "identified" and self.clock() >= self.confirm_after:
            self.confirm.setEnabled(True)
        if self.stage == "display":
            self.heading.setText("Responder card • Selected fields • %d s" %
                                 max(0, int(self.deadline-self.clock()+.999)))
        return True

    def clear(self):
        if self.stage in ("identified", "display"):
            self.helper.cancel()
            self.watch.stop()
            self.launch.setText("Temperance  •  Medical card")
        self.stage = "owner"
        self.back.setText("Clear and return to emergency guide")
        self.secret.setPlaceholderText("Profile passphrase")
        self.identity.clear()
        self.seat.setCurrentIndex(0)
        for widget in self.extra:
            widget.hide()
        super().clear()
