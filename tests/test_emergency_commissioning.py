# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import pytest

from velvet_interface.emergency_commissioning import Checklist, FILE, STEPS
from velvet_interface.founder_surface_launcher import build_parser


def test_review_wraps_and_only_bench_pass_closes():
    book = Checklist()
    for index in range(len(STEPS)):
        book.change(index, "Bench pass")
    assert book.next_open() is None
    for outcome in ("Issue", "Skipped", "Simulated", "Untested"):
        book.change(2, outcome)
        book.change(len(STEPS)-1)
        assert book.next_open() == 2


def test_restart_and_single_writer(tmp_path):
    tmp_path.chmod(0o700)
    first = Checklist(tmp_path)
    first.change(8, "Simulated")
    first.change(12)
    with pytest.raises(BlockingIOError):
        Checklist(tmp_path)
    first.close()
    resumed = Checklist(tmp_path)
    assert resumed.index == 12 and resumed.results[8] == "Simulated"
    assert set(json.loads((tmp_path / FILE).read_text())) == {"results", "index"}
    assert (tmp_path / FILE).stat().st_mode & 0o777 == 0o600
    resumed.close()


@pytest.mark.parametrize("data", ["{", "[]", '{"index":0,"results":["Bench pass"]}', "x"*4096])
def test_corruption_preserved(tmp_path, data):
    tmp_path.chmod(0o700)
    path = tmp_path / FILE
    path.write_text(data)
    path.chmod(0o600)
    with pytest.raises(ValueError):
        Checklist(tmp_path)
    assert path.read_text() == data


def test_unsafe_storage(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(PermissionError):
        Checklist(tmp_path)
    tmp_path.chmod(0o700)
    (tmp_path / FILE).symlink_to(tmp_path / "other")
    with pytest.raises(OSError):
        Checklist(tmp_path)


@pytest.fixture
def panel(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.readiness import ReadinessGuide
    app = QApplication.instance() or QApplication([])
    args = build_parser().parse_args(["--emergency-readiness", "--body-snapshot", str(tmp_path / "missing")])
    view = ReadinessGuide(None, args)
    view.resize(640, 330)
    view.show()
    app.processEvents()
    view.open_checks.click()
    yield view, app
    view.close()
    app.processEvents()


def test_small_screen_pause_and_results(panel):
    view, app = panel
    view.start.click()
    c = view.checklist
    assert not view.timer.isActive() and not any(label.text() for label in view.values)
    for index in range(len(STEPS)):
        app.processEvents()
        assert c.book.index == index
        assert (view.width(), view.height()) == (640, 330)
        assert c.title.sizeHint().width() <= c.title.width()
        assert c.counts.sizeHint().width() <= c.counts.width()
        assert c.detail.heightForWidth(c.detail.width()) <= c.detail.height(), c.detail.text()
        assert c.book.results[index] == "Untested"
        c.choices["Simulated"].click()
        c.next.click()
    assert c.pending.isEnabled()
    c.pending.click()
    assert c.book.index == 0
    c.choices["Issue"].click()
    c.back.click()
    assert view.currentIndex() == 0 and not view.timer.isActive()
    view.open_checks.click()
    view.start.click()
    assert c.book.results[0] == "Issue"
    c.choices["Issue"].click()
    assert c.book.results[0] == "Untested"


def test_confirmation_and_focus(panel):
    from PyQt5.QtCore import Qt
    view, app = panel
    view.start.click()
    c = view.checklist
    c.choices["Bench pass"].click()
    c.restart.click()
    view.app_state(Qt.ApplicationInactive)
    assert view.currentIndex() == 0
    view.open_checks.click()
    view.start.click()
    assert c.book.results[0] == "Bench pass" and not c.confirming
    c.restart.click()
    c.pending.click()
    assert set(c.book.results) == {"Untested"}


def test_failed_write_retains_guide(panel, tmp_path, monkeypatch):
    view, app = panel
    tmp_path.chmod(0o700)
    view.args.emergency_commissioning = tmp_path
    view.start.click()
    c = view.checklist
    c.choices["Issue"].click()
    def fail(*args, **kwargs):
        raise OSError("storage fault")
    monkeypatch.setattr(os, "replace", fail)
    c.choices["Bench pass"].click()
    assert not c.available and c.back.isEnabled()
    assert json.loads((tmp_path / FILE).read_text())["results"][0] == "Issue"
    c.back.click()
    assert view.currentIndex() == 0
