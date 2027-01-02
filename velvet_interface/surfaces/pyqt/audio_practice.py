# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in local audio for synthetic exercises only."""
import shutil
import sys
import time

from PyQt5.QtCore import QProcess, QTimer
from PyQt5.QtWidgets import QHBoxLayout, QPushButton

from .sensor_practice import SensorPractice


class AudioPractice(SensorPractice):
    def __init__(self, guide, model=None, clock=time.monotonic):
        super().__init__(guide, clock)
        self.model = model
        self.speaker = shutil.which("espeak-ng") or shutil.which("espeak")
        self.job = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.failed)
        self.talk = QPushButton("Voice reply")
        self.talk.clicked.connect(self.listen)
        self.assist = QPushButton("Passenger assist")
        self.assist.clicked.connect(self.passenger)
        layout = self.widget(1).layout()
        layout.removeWidget(self.ok)
        row = QHBoxLayout()
        self.reply_row = row
        for button in (self.ok, self.talk, self.assist):
            button.setMinimumHeight(48)
            row.addWidget(button)
        layout.insertLayout(3, row, 2)

    def select(self, sample):
        was_picker = self.currentIndex() == 2
        super().select(sample)
        if was_picker and self.currentIndex() == 1:
            self.assist.setEnabled(False)
            self.help.setText("I need help • Open caller guide")
            self.talk.setVisible(self.model is not None)
            self.speak("Practice. Are you okay?")

    def refresh(self):
        previous = self.second
        super().refresh()
        if self.deadline is None:
            return
        self.assist.setEnabled(self.ok.isEnabled())
        self.talk.setEnabled(self.ok.isEnabled() and self.job is None)
        if self.second and not previous:
            self.speak("Practice. Please respond. Passenger assistance is available.")

    def stop_audio(self):
        self.timeout.stop()
        job, self.job = self.job, None
        if job is not None:
            job.kill()
            job.deleteLater()

    def failed(self):
        self.stop_audio()
        self.banner.setText("PRACTICE   •   Audio unavailable. Use touch.")

    def start_job(self, program, args, listening):
        self.stop_audio()
        job = QProcess(self)
        self.job = job
        self.talk.setEnabled(False)
        job.setStandardErrorFile(QProcess.nullDevice())
        job.errorOccurred.connect(lambda error: self.failed() if job is self.job else None)
        job.finished.connect(lambda code, status: self.completed(job, code, status, listening))
        if listening:
            job.readyReadStandardOutput.connect(lambda: self.ready(job))
        self.timeout.start(10000 if listening else 7000)
        job.start(program, args)

    def speak(self, text):
        self.banner.setText("PRACTICE   •   No call or message sent")
        if self.speaker:
            self.start_job(self.speaker, [text], False)
        else:
            self.failed()

    def listen(self):
        if (self.model is None or self.job is not None or not self.talk.isEnabled()
                or self.deadline is None or self.clock() >= self.deadline):
            return
        self.banner.setText("PRACTICE   •   Preparing microphone…")
        self.start_job(sys.executable, ["-m", "velvet_interface.practice_listener",
                                        str(self.model)], True)

    def ready(self, job):
        if job is self.job and bytes(job.peek(6)) == b"ready\n":
            self.banner.setText("PRACTICE • Listening 4 s • “I am okay” or “I need help”")

    def completed(self, job, code, status, listening):
        if job is not self.job:
            return
        result = bytes(job.readAllStandardOutput()).strip()
        self.stop_audio()
        if self.deadline is None or self.clock() >= self.deadline:
            self.refresh()
            return
        if code or status != QProcess.NormalExit or result == b"unavailable":
            self.failed()
        elif listening:
            if result == b"ready\nok":
                self.finish("Voice reply received", "Practice only • Speaker identity unknown.", "voice")
            elif result == b"ready\nassist":
                self.passenger()
            elif result == b"ready\nhelp":
                self.end_practice()
            else:
                self.banner.setText("PRACTICE   •   Unclear reply. Retry or use touch.")

    def passenger(self):
        if self.currentIndex() != 1 or not self.assist.isEnabled():
            return
        self.finish("Passenger assisting", "Occupant status unknown. Open the guide to rehearse a call.", "assist")
        self.help.setText("Open caller guide • Nothing sent")
        self.assist.setEnabled(False)

    def finish(self, title, detail, outcome):
        self.stop_audio()
        self.banner.setText("PRACTICE   •   No call or message sent")
        self.talk.hide()
        self.assist.setEnabled(self.deadline is not None and self.clock() >= self.deadline)
        super().finish(title, detail, outcome)

    def reset(self):
        self.stop_audio()
        self.banner.setText("PRACTICE   •   No call or message sent")
        super().reset()
