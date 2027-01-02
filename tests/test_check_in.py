# SPDX-License-Identifier: GPL-3.0-only
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5.QtWidgets")
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from velvet_interface.surfaces.pyqt.check_in import CheckInPractice, QtEmergencyGuide


@pytest.fixture
def practice():
    app = QApplication.instance() or QApplication([])
    now = [0]
    view = CheckInPractice(QtEmergencyGuide(), lambda: now[0])
    view.resize(640, 330)
    view.show()
    app.processEvents()
    view.launch.click()
    app.processEvents()
    assert view.timer.isActive() and "15 s" in view.question.text()
    yield view, now
    view.close()


@pytest.mark.parametrize("elapsed", [14.99, 15, 45])
def test_answer_boundary(practice, elapsed):
    view, now = practice
    now[0] = elapsed
    view.ok.click()
    assert ("Response received" if elapsed < 15 else "Status unknown") in view.question.text()
    assert not view.timer.isActive()
    view.help.click()
    assert view.currentIndex() == 0 and not view.question.text()


def test_silence(practice):
    view, now = practice
    position = view.help.geometry()
    now[0] = 16
    view.timer.timeout.emit()
    QApplication.processEvents()
    assert view.help.geometry() == position
    assert "Status unknown" in view.question.text()
    assert view.ok.isHidden() and view.currentIndex() == 1
    assert "No call or message sent" in view.banner.text()


@pytest.mark.parametrize("action", ["help", "cancel", "hide", "inactive"])
def test_clear_and_restart(practice, action):
    view, now = practice
    if action == "hide":
        view.hide()
        view.show()
    elif action == "inactive":
        view.app_state(Qt.ApplicationInactive)
    else:
        getattr(view, action).click()
    now[0] += 90
    view.refresh()
    assert view.currentIndex() == 0 and not view.timer.isActive()
    assert not view.question.text() and not view.note.text()
    view.launch.click()
    assert "15 s" in view.question.text()


def test_combined_guide(tmp_path):
    from velvet_interface.surfaces.pyqt.contact_draft import ContactGuide
    from velvet_interface.surfaces.pyqt.helper_guide import HelperGuide

    app = QApplication.instance() or QApplication([])
    contact = ContactGuide(tmp_path / "contacts", tmp_path / "gps", None, lambda: True)
    medical = HelperGuide(contact, tmp_path, lambda: True)
    view = CheckInPractice(medical)
    view.resize(640, 330)
    view.show()
    app.processEvents()
    for button in (medical.launch, view.launch, contact.launch, contact.guide.reveal):
        assert button.isVisible() and button.width() >= button.sizeHint().width()
    assert view.width() == 640 and view.height() == 330
    view.launch.click()
    view.help.click()
    assert medical.currentIndex() == contact.currentIndex() == 0
    assert not contact.guide.reveal.isChecked()
    assert medical.helper.state == "closed"
    medical.launch.click()
    assert medical.currentIndex() == 1
    view.close()
