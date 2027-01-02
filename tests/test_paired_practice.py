# SPDX-License-Identifier: GPL-3.0-only
import os
import pytest


def test_paired_window_cancels_and_expires():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    slot_type = pytest.importorskip("velvet_communications.temperance").PracticeSlot
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.paired_practice import PairedPractice

    app = QApplication.instance() or QApplication([])
    now = [0]
    slot = slot_type("a"*32, clock=lambda: now[0])
    window = PairedPractice(slot)
    window.resize(800, 480)
    window.show()
    app.processEvents()
    window.button.click()
    assert slot.poll() == "waiting"
    window.button.click()
    assert slot.poll() == "cancelled"
    window.button.click()
    now[0] = 10
    window.refresh()
    assert "No pickup confirmed" in window.banner.text()
    assert not window.timer.isActive()
    window.button.click()
    window.hide()
    assert slot.poll() == "cancelled"
