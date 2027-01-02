# SPDX-License-Identifier: GPL-3.0-only
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5.QtWidgets")
from PyQt5.QtWidgets import QApplication
from velvet_interface.practice_recovery import SimulatedPhone
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
from velvet_interface.surfaces.pyqt.phone_practice import PhonePractice


@pytest.fixture
def exercise():
    app = QApplication.instance() or QApplication([])
    views = []

    def open_case(failure):
        now = [0]
        slot = None if failure == "offline" else SimulatedPhone(failure, lambda: now[0])
        view = PhonePractice(QtEmergencyGuide(), slot, lambda: True, clock=lambda: now[0])
        views.append(view)
        view.resize(640, 330)
        view.show()
        app.processEvents()
        view.launch.click()
        view.options[0].click()
        now[0] = 15
        view.refresh()
        assert not view.alternative.isVisible()
        now[0] = 30
        view.refresh()
        now[0] = 31
        view.poll_phone()
        app.processEvents()
        assert view.alternative.isVisible()
        for button in (view.phone, view.alternative, view.assist, view.help):
            if button.isVisible():
                assert button.width() >= button.sizeHint().width()
        return view, now

    yield open_case
    for view in views:
        view.close()
    app.processEvents()


@pytest.mark.parametrize("failure", ["offline", "no-pickup", "reply-lost"])
def test_manual_path(exercise, failure):
    view, now = exercise(failure)
    if view.slot:
        view.phone.click()
        now[0] += 2
        view.poll_phone()
        assert view.slot.poll() == ("waiting" if failure == "no-pickup" else "collected")
    view.alternative.click()
    QApplication.processEvents()
    if view.slot:
        assert view.slot.poll() == "cancelled"
    assert not view.watch.isActive() and view.phone.isHidden()
    assert (view.width(), view.height()) == (640, 330)
    assert view.note.heightForWidth(view.note.width()) <= view.note.height()
    assert view.question.sizeHint().width() <= view.question.width()
    now[0] += 20
    view.poll_phone()
    assert "another phone" in view.question.text()
    assert view.court.stage == "unanswered"
    view.assist.click()
    assert view.court.stage == "assist"
    view.help.click()
    assert view.currentIndex() == 0 and not view.note.text()


@pytest.mark.parametrize("failure,expected", [
    ("no-pickup", "did not collect"), ("reply-lost", "unconfirmed")])
def test_timeout_never_retries(exercise, failure, expected):
    view, now = exercise(failure)
    view.phone.click()
    now[0] += 10
    view.poll_phone()
    assert expected in view.note.text() and view.alternative.isVisible()
    assert not view.pending and not view.watch.isActive()
    view.offer()
    assert view.slot.poll() in ("timeout", "unconfirmed")
    view.help.click()
    assert view.currentIndex() == 0


@pytest.mark.parametrize("method", ["start", "poll", "cancel", "stalled", "unexpected"])
def test_faults_leave_touch_available(exercise, method, monkeypatch):
    view, now = exercise("no-pickup")

    def fail():
        raise OSError("simulated network loss")

    if method == "start":
        monkeypatch.setattr(view.slot, "start", fail)
    view.phone.click()
    if method == "poll":
        monkeypatch.setattr(view.slot, "poll", fail)
    elif method == "cancel":
        monkeypatch.setattr(view.slot, "cancel", fail)
        view.alternative.click()
    elif method == "stalled":
        monkeypatch.setattr(view.slot, "poll", lambda: "waiting")
        now[0] += 10
    elif method == "unexpected":
        monkeypatch.setattr(view.slot, "poll", lambda: ["connected"])
    view.poll_phone()
    assert not view.pending and not view.watch.isActive()
    assert view.court.stage == "unanswered"
    assert view.help.isEnabled() and view.assist.isEnabled()
    view.help.click()
    assert view.currentIndex() == 0


def test_isolated_cli():
    from velvet_interface.founder_surface_launcher import build_parser

    parser = build_parser()
    args = ["--practice-recovery", "reply-lost"]
    assert parser.parse_args(args).practice_phone is None
    for flag in ("--contact-link", "--practice-phone"):
        with pytest.raises(SystemExit):
            parser.parse_args(args + [flag] + ["test"] * 6)
