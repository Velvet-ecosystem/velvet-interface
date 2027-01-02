# SPDX-License-Identifier: GPL-3.0-only
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5.QtWidgets")
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
from velvet_interface.surfaces.pyqt.sensor_practice import SensorPractice, SCENARIOS


@pytest.fixture
def screen():
    app = QApplication.instance() or QApplication([])
    now = [0]
    view = SensorPractice(QtEmergencyGuide(), lambda: now[0])
    view.resize(640, 330)
    view.show()
    app.processEvents()
    view.launch.click()
    app.processEvents()
    assert view.currentIndex() == 2 and not view.timer.isActive()
    assert view.width() == 640 and view.height() == 330
    yield view, now
    view.close()


@pytest.mark.parametrize("index,reason", [(2, "expired"), (3, "mismatch"), (4, "empty")])
def test_invalid_readings(screen, index, reason):
    view, now = screen
    view.options[index].click()
    QApplication.processEvents()
    assert reason in view.status.text()
    assert view.status.sizeHint().width() <= view.status.width()
    assert view.currentIndex() == 2 and not view.timer.isActive()
    assert view.scenario is view.deadline is None
    view.options[0].click()
    assert view.timer.isActive()


@pytest.mark.parametrize("field", ["presence_age", "alert_age"])
def test_freshness(field):
    for age in (-1, 5, float("nan")):
        assert SCENARIOS[0]._replace(**{field: age}).rejection()
    assert not SCENARIOS[0]._replace(**{field: 4}).rejection()


@pytest.mark.parametrize("index", [0, 1])
def test_escalation(screen, index):
    view, now = screen
    view.options[index].click()
    view.ok.click()
    assert view.timer.isActive()
    assert SCENARIOS[index].alert_seat in view.note.text()
    now[0] = 14.99
    view.refresh()
    assert not view.second
    now[0] = 15
    view.timer.timeout.emit()
    assert view.second and "15 s" in view.question.text()
    view.options[1-index].click()
    assert view.scenario is SCENARIOS[index] and view.deadline == 30
    now[0] = 30
    view.ok.click()
    assert not view.timer.isActive() and "Status unknown" in view.question.text()
    assert view.currentIndex() == 1
    view.help.click()
    assert view.currentIndex() == 0 and view.scenario is None


@pytest.mark.parametrize("elapsed", [1, 15, 29.99])
def test_acknowledgement(screen, elapsed):
    view, now = screen
    view.options[0].click()
    now[0] = elapsed
    view.refresh()
    view.ok.click()
    now[0] = 90
    view.refresh()
    assert view.question.text() == "Response received"
    assert not view.timer.isActive()


@pytest.mark.parametrize("action", ["cancel", "help", "hide", "inactive"])
def test_interrupt_second_prompt(screen, action):
    view, now = screen
    view.options[0].click()
    now[0] = 16
    view.refresh()
    assert "14 s" in view.question.text()
    if action == "hide":
        view.hide()
        view.show()
    elif action == "inactive":
        view.app_state(Qt.ApplicationInactive)
    else:
        getattr(view, action).click()
    assert not view.second and view.scenario is None and not view.timer.isActive()
    assert view.currentIndex() == 0 and not view.status.text()
    view.launch.click()
    view.options[-1].click()
    now[0] += 15
    view.refresh()
    assert not view.timer.isActive() and "Status unknown" in view.question.text()


def test_delayed_ui(screen):
    view, now = screen
    view.options[1].click()
    now[0] = 35
    view.refresh()
    assert "interrupted" in view.question.text() and not view.timer.isActive()
