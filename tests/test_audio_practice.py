# SPDX-License-Identifier: GPL-3.0-only
import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5.QtWidgets")
from PyQt5.QtCore import Qt, QProcess
from PyQt5.QtWidgets import QApplication
from velvet_interface.practice_listener import classify, listen
from velvet_interface.surfaces.pyqt.audio_practice import AudioPractice
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide


@pytest.fixture
def screen(tmp_path):
    app = QApplication.instance() or QApplication([])
    now = [0]
    view = AudioPractice(QtEmergencyGuide(), tmp_path / "missing", lambda: now[0])
    view.speaker = None
    view.resize(640, 330)
    view.show()
    app.processEvents()
    view.launch.click()
    view.options[0].click()
    now[0] = 1
    view.refresh()
    app.processEvents()
    assert view.width() == 640 and view.height() == 330
    for button in (view.talk, view.ok, view.assist, view.help):
        assert button.isVisible() and button.width() >= button.sizeHint().width()
    yield view, now
    view.close()
    app.processEvents()


def drain(view):
    end = time.monotonic() + 3
    while view.job is not None and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(.005)
    assert view.job is None


@pytest.mark.parametrize("words,token", [
    ("I am okay", "ok"), ("i need help", "help"), ("passenger assisting", "assist"),
    ("I am not okay", "unknown"), ("okay", "unknown"), ("", "unknown"),
    ("i am okay i need help", "unknown")])
def test_fixed_replies(words, token):
    assert classify(words) == token


def test_missing_model(screen):
    v, _ = screen
    assert listen(v.model) == "unavailable"
    v.talk.click()
    drain(v)
    assert "unavailable" in v.banner.text() and v.timer.isActive()
    v.ok.click()
    assert "Response received" in v.question.text()


@pytest.mark.parametrize("token", ["ok", "assist", "help", "unknown"])
def test_worker_result(screen, token):
    v, _ = screen
    v.start_job(sys.executable, ["-c", "print('ready'); print(%r)" % token], True)
    drain(v)
    if token == "help":
        assert v.currentIndex() == 0
    elif token == "ok":
        assert "Voice reply" in v.question.text() and not v.timer.isActive()
    elif token == "assist":
        assert "Passenger assisting" in v.question.text() and "unknown" in v.note.text()
    else:
        assert "Unclear" in v.banner.text() and v.timer.isActive()


def test_second_prompt_and_stale_reply(screen, monkeypatch):
    v, now = screen
    calls = []
    v.speaker = "local"
    monkeypatch.setattr(v, "start_job", lambda program, args, listening: calls.append(args[0]))
    v.cancel.click()
    v.launch.click()
    v.options[1].click()
    now[0] += 15
    v.refresh()
    v.refresh()
    assert len(calls) == 2 and "Please respond" in calls[1]
    now[0] += 15
    v.refresh()
    assert v.assist.isEnabled() and not v.timer.isActive()
    v.assist.click()
    assert "Passenger assisting" in v.question.text()
    v.help.click()
    assert v.currentIndex() == 0


@pytest.mark.parametrize("action", ["focus", "deadline", "cancel", "touch", "timeout"])
def test_discard_worker(screen, action):
    v, now = screen
    v.start_job(sys.executable, ["-c", "import time; time.sleep(5)"], True)
    old = v.job
    assert old.waitForStarted(1500)
    if action == "focus":
        v.app_state(Qt.ApplicationInactive)
    elif action == "deadline":
        now[0] = 15
        v.refresh()
    elif action == "cancel":
        v.cancel.click()
    elif action == "timeout":
        v.timeout.timeout.emit()
    else:
        v.assist.click()
    assert v.job is None
    v.completed(old, 0, QProcess.NormalExit, True)
    assert "Voice reply" not in v.question.text()
    old.waitForFinished(1000)


def test_simulated_capture(tmp_path, monkeypatch):
    from types import SimpleNamespace

    class Mic:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, frames):
            assert frames == 64000
            return bytes(2 * frames), False

    decoder = SimpleNamespace(AcceptWaveform=lambda data: None,
                              FinalResult=lambda: '{"text": "passenger assisting"}')
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(RawInputStream=lambda **kw: Mic()))
    monkeypatch.setitem(sys.modules, "vosk", SimpleNamespace(
        SetLogLevel=lambda n: None, Model=lambda model_path: None,
        KaldiRecognizer=lambda model, rate: decoder))
    assert listen(str(tmp_path)) == "assist"
