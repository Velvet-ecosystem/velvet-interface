# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import time

import pytest

from test_gnss_live_status import _sensor_record, _write_snapshot
from velvet_interface.emergency_location import FreshLocation, MISSING, location_lines
from velvet_interface.location_recovery import Recovery, landmarks, spoken


def write(path, stamp=10, accuracy=5, longitude=-79.3832):
    record = _sensor_record(True, stamp)
    record["payload"]["timestamp"] = 90 + stamp
    record["payload"]["payload"].update(horizontal_accuracy_m=accuracy, longitude=longitude)
    _write_snapshot(path, [record])


@pytest.mark.parametrize("loss", ["absent", "corrupt", "no-fix", "older"])
def test_loss_and_reacquisition(tmp_path, loss):
    path = tmp_path / "body"
    write(path)
    cache = Recovery([("School", 43.6532, -79.3832)])
    live = cache.update(path, wall=100, monotonic=10)
    assert isinstance(live, FreshLocation) and "School" in cache.prompt
    if loss == "absent":
        path.unlink()
    elif loss == "corrupt":
        path.write_text("{")
    elif loss == "older":
        write(path, 9, longitude=10)
    else:
        _write_snapshot(path, [_sensor_record(False, 10)])
    old = cache.update(path, wall=102, monotonic=12)
    assert old[0].startswith("LAST KNOWN") and old[1] == live.coordinates
    assert "School" not in cache.prompt and not isinstance(old, FreshLocation)
    assert not isinstance(location_lines(path, wall=102, monotonic=12), FreshLocation)
    write(path, 13, longitude=20)
    new = cache.update(path, wall=103, monotonic=13)
    assert isinstance(new, FreshLocation) and "20.00000° E" in new.coordinates
    assert "School" not in cache.prompt


@pytest.mark.parametrize("wall,mono", [(160, 69), (159, 70), (99, 11), (101, 9)])
def test_original_fix_expiry(tmp_path, wall, mono):
    path = tmp_path / "body"
    write(path)
    cache = Recovery()
    cache.update(path, wall=100, monotonic=10)
    path.unlink()
    assert cache.update(path, wall=wall, monotonic=mono) == MISSING
    assert cache.fix is None


def test_landmark_lookup(tmp_path):
    path = tmp_path / "body"
    source = tmp_path / "points"

    def points(*names):
        source.write_text(json.dumps({"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"name": name},
             "geometry": {"type": "Point", "coordinates": [-79.3832, 43.6532]}}
            for name in names]}))
        return landmarks(source)

    assert not points("Good", "Bad\nlabel")
    write(path)
    cache = Recovery(points("School", "Cafe"))
    cache.update(path, wall=100, monotonic=10)
    assert "Several" in cache.prompt
    for accuracy in (0, 22, None):
        write(path, accuracy=accuracy)
        cache = Recovery(points("Cafe"))
        cache.update(path, wall=100, monotonic=10)
        assert "Cafe" not in cache.prompt


def test_spoken_digits():
    text = spoken("03.00010° S   105.30004° E")
    assert "Last recorded" in text
    assert "zero three point zero zero zero one zero degrees south" in text
    assert "one zero five point three zero zero zero four degrees east" in text


@pytest.fixture
def panel(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.recovery_guide import RecoveryGuide
    from velvet_interface.surfaces.pyqt.contact_draft import ContactGuide
    from velvet_interface.surfaces.pyqt.helper_guide import HelperGuide
    from velvet_interface.surfaces.pyqt.court_practice import CourtPractice

    app = QApplication.instance() or QApplication([])
    path = tmp_path / "body"
    record = _sensor_record(True, time.monotonic())
    record["payload"]["timestamp"] = time.time()
    _write_snapshot(path, [record])
    guide = RecoveryGuide(path)
    contact = ContactGuide(tmp_path / "contacts", None, None, lambda: True, guide=guide)
    view = CourtPractice(HelperGuide(contact, tmp_path, lambda: True))
    view.resize(640, 330)
    view.show()
    app.processEvents()
    guide.reveal.click()
    app.processEvents()
    yield guide, path, app, view
    view.close()
    app.processEvents()


def test_focus_and_layout(panel):
    from PyQt5.QtCore import Qt
    guide, path, app, view = panel
    guide.engine = None
    path.unlink()
    guide._refresh_location()
    app.processEvents()
    assert "LAST KNOWN" in guide.details[0].text()
    assert not guide.read.isEnabled()
    assert (view.width(), view.height()) == (640, 330)
    for widget in [guide.read, guide.reveal, *guide.details, guide.location]:
        assert guide.rect().contains(widget.geometry())
        assert widget.sizeHint().height() <= widget.height()
        assert widget.sizeHint().width() <= widget.width()
    guide.focus_changed(Qt.ApplicationInactive)
    assert not guide.reveal.isChecked() and guide.recovery.fix is None
    guide.reveal.click()
    assert tuple(line.text() for line in guide.details) == MISSING


def test_speech_process_and_expiry(panel):
    guide, path, app, view = panel
    # Synthetic speech sink. Exercise actual QProcess pipes without speaker access.
    program = path.parent / "sink"
    program.write_text("#!/bin/sh\nread -r words || :\nprintf '%s' \"$words\" > \"$0.out\"\nexec sleep 5\n")
    program.chmod(0o700)
    guide.engine = str(program)
    guide._refresh_location()
    guide.read.click()
    job = guide.job
    assert job and job.arguments() == ["--stdin"]
    output = path.parent / "sink.out"
    limit = time.monotonic() + 2
    while time.monotonic() < limit and (not output.exists() or not output.stat().st_size):
        app.processEvents()
        time.sleep(.01)
    assert output.read_text() == spoken(guide.details[1].text())
    assert "LAST KNOWN" in guide.details[0].text()
    guide.recovery.fix = guide.recovery.fix._replace(wall=time.time()-61)
    guide._refresh_location()
    assert guide.job is None and guide.recovery.fix is None
    job.waitForFinished(500)


def test_same_sample_cannot_restore_current_after_loss(tmp_path):
    path = tmp_path / "body"
    cache = Recovery()
    write(path)
    cache.update(path, wall=100, monotonic=10)
    path.unlink()
    cache.update(path, wall=100.1, monotonic=10.1)
    write(path)
    assert cache.update(path, wall=100.2, monotonic=10.2)[0].startswith("LAST KNOWN")
    write(path, 10.3)
    assert isinstance(cache.update(path, wall=100.4, monotonic=10.4), FreshLocation)
