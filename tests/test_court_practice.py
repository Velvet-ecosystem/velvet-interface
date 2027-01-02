# SPDX-License-Identifier: GPL-3.0-only
import os

import pytest

from velvet_interface.practice_court import PracticeCourt


@pytest.mark.parametrize("start", ["driver", "passenger", "manual"])
def test_order_and_terminal_states(start):
    court = PracticeCourt()
    court.step("repeat")
    court.step("unanswered")
    assert court.report is None
    court.step(start)
    if start != "manual":
        court.step("unanswered")
        assert court.stage == start
    court.step("repeat")
    assert court.stage == ("manual" if start == "manual" else "repeat")
    court.step("unanswered")
    assert court.report.sarah == "Manual review only"
    for event in ("voice", "touch", "repeat", "driver", "verified", "send", "move"):
        court.step(event)
        assert court.stage == "unanswered" and court.report.charlotte == "Controls disabled"
    court.step("assist")
    assert court.report.sarah == "Status unknown"
    court.step("clear")
    assert court.report is None


@pytest.fixture
def screen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.court_practice import CourtPractice
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide

    app = QApplication.instance() or QApplication([])
    now = [0]
    view = CourtPractice(QtEmergencyGuide(), clock=lambda: now[0])
    view.resize(640, 330)
    view.show()
    app.processEvents()
    view.launch.click()
    yield view, now, app
    view.close()
    app.processEvents()


def check_layout(view, app):
    app.processEvents()
    assert (view.width(), view.height()) == (640, 330)
    for _, label in view.roles:
        assert label.isVisible() and label.sizeHint().width() <= label.width()
        assert label.sizeHint().height() <= label.height()
    assert view.help.isVisible() and view.cancel.isVisible()
    assert view.question.sizeHint().width() <= view.question.width()
    assert view.note.heightForWidth(view.note.width()) <= view.note.height()
    assert view.court.report.charlotte == "Controls disabled"


@pytest.mark.parametrize("index", [0, 1, 5])
def test_silence_and_handoff(screen, index):
    v, now, app = screen
    v.options[index].click()
    assert v.court.stage == ("driver" if index == 0 else "passenger" if index == 1 else "manual")
    assert v.job is None
    check_layout(v, app)
    now[0] = 15
    v.refresh()
    if index != 5:
        assert v.court.report.sarah == "First unanswered"
        check_layout(v, app)
        now[0] = 30
        v.refresh()
    assert v.court.report.sarah == "Manual review only"
    check_layout(v, app)
    v.assist.click()
    assert v.court.stage == "assist"
    check_layout(v, app)
    v.help.click()
    assert v.currentIndex() == 0 and v.court.report is None
    assert all(not label.text() for _, label in v.roles)


@pytest.mark.parametrize("action", ["touch", "voice", "cancel", "hide", "interrupt", "help"])
def test_early_exit(screen, action):
    v, now, app = screen
    for index in (2, 3, 4):
        v.options[index].click()
        assert v.court.report is None
    v.options[0].click()
    now[0] = 16
    if action == "interrupt":
        now[0] = 34
    v.refresh()
    if action == "touch":
        v.ok.click()
        assert v.court.stage == "touch"
    elif action == "voice":
        from PyQt5.QtCore import QProcess
        class Reply:
            def readAllStandardOutput(self):
                return b"ready\nok\n"

            def kill(self):
                pass

            def deleteLater(self):
                pass

        v.job = Reply()
        v.completed(v.job, 0, QProcess.NormalExit, True)
        assert v.court.report.sarah == "Speaker unknown"
    elif action == "interrupt":
        assert v.court.report.sarah == "No escalation"
    else:
        if action == "hide":
            v.hide()
        else:
            getattr(v, action).click()
        assert v.court.report is None
    now[0] += 60
    v.refresh()
    assert not v.timer.isActive() and v.court.stage != "unanswered"


def test_voice_controls_on_small_screen(screen, monkeypatch):
    v, now, app = screen
    calls = []
    v.model = "synthetic"
    v.audio_enabled = True
    v.speaker = "simulated"
    monkeypatch.setattr(v, "start_job", lambda *args: calls.append(args))
    v.options[1].click()
    now[0] = 1
    v.refresh()
    check_layout(v, app)
    assert v.talk.isVisible() and v.talk.width() >= v.talk.sizeHint().width()
    assert len(calls) == 1
    now[0] = 15
    v.refresh()
    assert len(calls) == 2 and v.court.stage == "repeat"
    v.assist.click()
    assert v.court.report.sarah == "Status unknown"
    check_layout(v, app)
