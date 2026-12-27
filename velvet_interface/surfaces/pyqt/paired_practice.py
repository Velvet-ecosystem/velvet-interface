# SPDX-License-Identifier: GPL-3.0-only
"""Parked Founder rehearsal on a dedicated pairing listener."""
import argparse
import ipaddress
import sys
from pathlib import Path
from threading import Thread

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide

MESSAGES = {
    "idle": "Ready to practice",
    "waiting": "Check practice on the selected phone",
    "collected": "Request taken • Waiting for reply",
    "timeout": "No pickup confirmed",
    "unconfirmed": "No reply confirmed",
    "cancelled": "Cancelled on Founder",
    "revoked": "Device access removed",
    "declined": "Phone declined practice",
    "unavailable": "Phone reported unavailable",
    "dialer_preview": "Phone reported practice preview",
}


class PairedPractice(QWidget):
    def __init__(self, slot):
        super().__init__()
        self.slot = slot
        self.setWindowTitle("Temperance • Paired rehearsal")
        layout = QVBoxLayout(self)
        self.banner = QLabel()
        self.banner.setAlignment(Qt.AlignCenter)
        self.banner.setStyleSheet("background: #ffd99a; color: #121922; font: bold 18px;")
        self.banner.setFixedHeight(40)
        layout.addWidget(self.banner)
        guide = QtEmergencyGuide()
        guide.call.setText("Practice only • Do not dial")
        layout.addWidget(guide, 1)
        self.button = QPushButton()
        self.button.setFixedHeight(52)
        self.button.clicked.connect(self.toggle)
        layout.addWidget(self.button)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.setInterval(100)
        self.refresh()

    def toggle(self):
        if self.timer.isActive():
            self.slot.cancel()
        else:
            self.slot.start()
        self.refresh()

    def refresh(self):
        state = self.slot.poll()
        self.banner.setText("PRACTICE   /   " + MESSAGES[state] + "   /   No call placed")
        if state in ("waiting", "collected"):
            self.button.setText("Cancel rehearsal")
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
            self.button.setText("Offer practice to phone ending " + self.slot.device[-6:])

    def hideEvent(self, event):
        self.slot.cancel()
        self.refresh()
        super().hideEvent(event)


def main():
    from velvet_communications.pairing_host import PairingBench
    from velvet_communications.temperance import PracticeSlot

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("address", type=ipaddress.IPv4Address)
    parser.add_argument("certificate", type=Path)
    parser.add_argument("private_key", type=Path)
    parser.add_argument("device")
    parser.add_argument("--port", type=int, default=8744)
    args = parser.parse_args()
    if not any(args.address in ipaddress.ip_network(net) for net in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        parser.error("use the private Founder LAN address")
    if args.private_key.stat().st_mode & 0o077:
        parser.error("private key must be owner-only")
    slot = PracticeSlot(args.device)
    app = QApplication(sys.argv[:1])
    with PairingBench((str(args.address), args.port), args.directory, "founder",
                      args.certificate, args.private_key, practice=slot) as server:
        if (slot.device, "active") not in server.registry.devices():
            parser.error("select an approved Founder device")
        window = PairedPractice(slot)
        window.resize(800, 480)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            window.show()
            return app.exec_()
        finally:
            slot.cancel()
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    sys.exit(main())
