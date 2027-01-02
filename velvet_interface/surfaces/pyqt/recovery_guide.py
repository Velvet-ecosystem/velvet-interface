# SPDX-License-Identifier: GPL-3.0-only
"""Optional local readback and temporary last-known display."""
import shutil

from PyQt5.QtCore import QProcess, Qt, QTimer
from PyQt5.QtWidgets import QApplication, QPushButton

from velvet_interface.location_recovery import Recovery, landmarks, spoken
from .emergency_guide import QtEmergencyGuide


class RecoveryGuide(QtEmergencyGuide):
    def __init__(self, snapshot, road_path=None, landmark_path=None):
        super().__init__(snapshot, road_path)
        self.recovery = Recovery(landmarks(landmark_path))
        self.engine = shutil.which("espeak-ng") or shutil.which("espeak")
        self.job = None
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.timeout.connect(self.stop_readback)
        self.read = QPushButton()
        self.read.setMinimumHeight(44)
        self.read.clicked.connect(self.toggle_readback)
        self.layout_box.itemAt(self.button_row).layout().addWidget(self.read)
        self.read.hide()
        QApplication.instance().applicationStateChanged.connect(self.focus_changed)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.height() < 400:
            self.layout_box.setContentsMargins(12, 2, 12, 2)

    def focus_changed(self, state):
        if state != Qt.ApplicationActive:
            self.reveal.setChecked(False)

    def _toggle_location(self, show):
        self.read.setVisible(show)
        if not show:
            self.stop_readback()
            self.recovery.clear()
            self.location.setText(self.recovery.prompt)
        super()._toggle_location(show)

    def _refresh_location(self):
        if not self.isVisible() or not self.reveal.isChecked():
            return
        lines = self.recovery.update(self.body_snapshot, self.roads, reading=self.job is not None)
        if not self.recovery.fix:
            self.stop_readback()
        self.location.setText(self.recovery.prompt)
        self.display_lines(lines)
        self.read.setEnabled(bool(self.engine and self.recovery.fix))
        self.read.setText("Stop readback • Resume GPS" if self.job else
                          "Read coordinates aloud" if self.engine else "Local voice unavailable")

    def toggle_readback(self):
        if self.job:
            self.stop_readback()
            self._refresh_location()
            return
        if not self.engine or not self.isVisible() or not self.reveal.isChecked():
            return
        # Pin exactly the displayed pair. Recheck its original age before speaking.
        self.recovery.update(self.body_snapshot, reading=True)
        if not self.recovery.fix:
            self._refresh_location()
            return
        job = QProcess(self)
        self.job = job
        job.setStandardErrorFile(QProcess.nullDevice())
        job.setStandardOutputFile(QProcess.nullDevice())
        job.errorOccurred.connect(lambda error: self.done(job, False))
        job.finished.connect(lambda code, status: self.done(job, code == 0 and status == QProcess.NormalExit))
        self.limit.start(25000)
        self._refresh_location()
        if job is self.job:
            job.start(self.engine, ["--stdin"])
            if job is self.job:
                job.write(spoken(self.recovery.fix.position).encode("ascii"))
                job.closeWriteChannel()

    def done(self, job, success):
        if job is not self.job:
            return
        if not success:
            self.engine = None
        self.stop_readback()
        self._refresh_location()

    def stop_readback(self):
        self.limit.stop()
        job, self.job = self.job, None
        if job is not None:
            job.kill()
            job.deleteLater()
