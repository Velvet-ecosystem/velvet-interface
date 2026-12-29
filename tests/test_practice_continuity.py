# SPDX-License-Identifier: GPL-3.0-only
import os
import subprocess
import sys

import pytest

from velvet_interface.practice_continuity import NAME, PracticeMarker

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def root(tmp_path):
    tmp_path.chmod(0o700)
    return tmp_path


def test_single_writer_and_permissions(root):
    first = PracticeMarker(root)
    with pytest.raises(BlockingIOError):
        PracticeMarker(root)
    first.save("check")
    assert (root / NAME).stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError):
        first.save("check")
    first.close()
    root.chmod(0o755)
    with pytest.raises(PermissionError):
        PracticeMarker(root)


def test_no_symlink(root):
    target = root / "other"
    target.write_bytes(b"untouched")
    (root / NAME).symlink_to(target)
    with pytest.raises(OSError):
        PracticeMarker(root)
    assert target.read_bytes() == b"untouched"


def test_failed_update_preserves_old_marker(root, monkeypatch):
    marker = PracticeMarker(root)
    marker.save("check")
    def fail(*args, **kwargs):
        raise OSError("simulated storage failure")
    with monkeypatch.context() as m:
        m.setattr(os, "replace", fail)
        with pytest.raises(OSError):
            marker.save("phone")
    marker.close()
    again = PracticeMarker(root)
    assert again.state == "check"
    again.clear()
    again.save("check")
    again.close()


@pytest.fixture
def show(root):
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.practice_recovery import SimulatedPhone
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
    from velvet_interface.surfaces.pyqt.phone_practice import PhonePractice
    from velvet_interface.surfaces.pyqt.practice_review import PracticeReview

    app = QApplication.instance() or QApplication([])
    views = []

    def create():
        now = [0]
        slot = SimulatedPhone("reply-lost", lambda: now[0])
        v = PhonePractice(QtEmergencyGuide(), slot, lambda: True, clock=lambda: now[0])
        v.review = PracticeReview(v, root)
        views.append(v)
        v.resize(640, 330)
        v.show()
        app.processEvents()
        return v, now

    yield create
    for v in views:
        v.close()
        if v.review.marker:
            v.review.marker.close()
    app.processEvents()


@pytest.mark.parametrize("stage", ["check", "phone"])
def test_abrupt_exit_and_manual_review(root, show, stage):
    script = """
import os, sys
from PyQt5.QtWidgets import QApplication
from velvet_interface.practice_recovery import SimulatedPhone
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
from velvet_interface.surfaces.pyqt.phone_practice import PhonePractice
from velvet_interface.surfaces.pyqt.practice_review import PracticeReview

app = QApplication([])
now = [0]
v = PhonePractice(QtEmergencyGuide(), SimulatedPhone("reply-lost", lambda: now[0]),
                  lambda: True, clock=lambda: now[0])
v.review = PracticeReview(v, sys.argv[1])
v.show()
app.processEvents()
v.launch.click()
v.options[0].click()
assert v.timer.isActive()
if sys.argv[2] == "phone":
    for now[0] in (15, 30):
        v.refresh()
    now[0] = 31
    v.poll_phone()
    v.phone.click()
    assert v.pending
os._exit(37)
"""
    result = subprocess.run([sys.executable, "-c", script, str(root), stage], timeout=12)
    assert result.returncode == 37
    assert list(root.iterdir()) == [root / NAME]
    assert (root / NAME).read_bytes() == (stage + "\n").encode()
    v, now = show()
    assert v.currentIndex() == 0 and v.slot.poll() == "idle"
    v.launch.click()
    assert v.currentWidget() is v.review
    assert "unknown" in v.review.detail.text()
    assert not v.timer.isActive() and not v.watch.isActive() and v.job is None
    assert (v.width(), v.height()) == (640, 330)
    v.review.back.click()
    assert (root / NAME).exists()
    v.launch.click()
    v.review.dismiss.click()
    assert not (root / NAME).exists()
    assert v.currentIndex() == 0 and v.slot.poll() == "idle"
    v.launch.click()
    assert v.currentIndex() == 2 and not v.timer.isActive()


@pytest.mark.parametrize("exit_path", ["hide", "cancel", "help", "assist", "reply"])
def test_exit_policy(root, show, exit_path):
    v, now = show()
    v.launch.click()
    v.options[2].click()
    assert not (root / NAME).exists()
    v.options[0].click()
    now[0] = 2
    v.refresh()
    if exit_path == "hide":
        v.hide()
    elif exit_path == "reply":
        v.ok.click()
    else:
        getattr(v, exit_path).click()
    assert (root / NAME).exists() == (exit_path in ("hide", "assist"))
    assert not v.timer.isActive()


def test_corrupt_data_never_becomes_a_command(root, show):
    path = root / NAME
    path.write_bytes(b"start phone")
    path.chmod(0o600)
    v, _ = show()
    v.launch.click()
    assert "unreadable" in v.review.detail.text()
    assert v.slot.poll() == "idle"
    v.review.dismiss.click()
    assert not path.exists()


def test_storage_failure_blocks_preview_only(show, monkeypatch):
    v, now = show()
    v.launch.click()
    v.options[0].click()
    for now[0] in (15, 30):
        v.refresh()
    now[0] = 31
    v.poll_phone()
    def fail(stage):
        raise OSError("no space")
    monkeypatch.setattr(v.review.marker, "save", fail)
    v.phone.click()
    assert v.slot.poll() == "idle" and not v.pending
    assert v.alternative.isVisible() and v.assist.isEnabled()
    v.help.click()
    assert v.currentIndex() == 0 and not v.launch.isEnabled()


def test_preview_cancel_precedes_marker_clear(root, show, monkeypatch):
    v, now = show()
    v.launch.click()
    v.options[0].click()
    for now[0] in (15, 30):
        v.refresh()
    now[0] = 31
    v.poll_phone()
    v.phone.click()
    before = []
    cancel = v.slot.cancel

    def observe():
        before.append((root / NAME).read_bytes())
        cancel()

    monkeypatch.setattr(v.slot, "cancel", observe)
    v.cancel.click()
    assert before == [b"phone\n"] and v.slot.poll() == "cancelled"
    assert not (root / NAME).exists()
    assert v.launch.text() == "Practice scenarios"


def test_manual_mode_and_notice(root):
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.check_in import CheckInPractice
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
    from velvet_interface.surfaces.pyqt.practice_review import PracticeReview
    from velvet_interface.founder_surface_launcher import build_parser

    assert build_parser().parse_args(["--practice-continuity", str(root)]).practice_continuity == root
    app = QApplication.instance() or QApplication([])
    v = CheckInPractice(QtEmergencyGuide())
    v.review = PracticeReview(v, root)
    v.show()
    app.processEvents()
    v.launch.click()
    assert (root / NAME).read_bytes() == b"check\n"
    v.hide()
    v.show()
    v.launch.click()
    assert v.currentWidget() is v.review
    v.review.dismiss.click()
    v.launch.click()
    assert v.timer.isActive()
    v.cancel.click()
    assert not (root / NAME).exists()
    v.close()
    v.review.marker.close()
