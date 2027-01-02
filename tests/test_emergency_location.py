# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import time

import pytest

from test_gnss_live_status import _sensor_record, _write_snapshot, _health_record
from velvet_interface.emergency_location import MISSING, load_roads, location_lines, nearby


def project(path, record, age=.5, extra=()):
    _write_snapshot(path, [record, *extra])
    return location_lines(path, wall=100+age, monotonic=10+age)


def test_recent_and_old(tmp_path):
    path = tmp_path / "body"
    record = _sensor_record(True, 10)
    p = record["payload"]["payload"]
    p["sentence_type"] = "RMC"
    lines = project(path, record)
    assert "Travel S" in lines[0]
    assert lines[1] == "43.65320° N   79.38320° W"
    assert lines[2] == "Accuracy unknown"
    assert lines[3] == "Road unknown"
    assert project(path, record, 1)[0].startswith("LAST KNOWN")
    assert project(path, record, 61) == MISSING
    assert project(path, record, -.1) == MISSING
    assert location_lines(path, wall=200, monotonic=10) == MISSING
    assert project(path, record, extra=[_health_record()])[0].startswith("LAST KNOWN")
    record["payload"]["stale_after_ms"] = 60000
    assert project(path, record, 3)[0].startswith("LAST KNOWN")
    assert project(path, _sensor_record(False, 10)) == MISSING


def test_quality_and_motion(tmp_path):
    record = _sensor_record(True, 10)
    p = record["payload"]["payload"]
    p["sentence_type"] = "GGA"
    path = tmp_path / "body"
    lines = project(path, record)
    assert "Course unknown" in lines[0]
    assert lines[2] == "Accuracy unknown • HDOP 0.8"
    p.update(sentence_type="RMC", speed_kmh=0, horizontal_accuracy_m=4.2)
    lines = project(path, record)
    assert "Course unknown" in lines[0] and "5 m" in lines[2]
    p.update(speed_kmh=12, course_deg=359.9, latitude=-45, longitude=100)
    lines = project(path, record)
    assert "Travel N" in lines[0] and "S" in lines[1] and "E" in lines[1]


@pytest.mark.parametrize("key,value", [
    ("latitude", 90.1), ("longitude", -181), ("latitude", True),
    ("longitude", float("nan")), ("latitude", None), ("has_fix", 1),
])
def test_invalid_fix(tmp_path, key, value):
    record = _sensor_record(True, 10)
    record["payload"]["payload"][key] = value
    assert project(tmp_path / "body", record) == MISSING


def test_no_untrusted_or_missing_data(tmp_path):
    path = tmp_path / "body"
    assert location_lines(path) == MISSING
    path.write_text("{")
    assert location_lines(path) == MISSING
    record = _sensor_record(True, 10)
    record["payload"]["module_id"] = "other"
    assert project(path, record) == MISSING
    record = _sensor_record(True, 10)
    record["payload"]["payload"]["command"] = "forbidden"
    assert project(path, record) == MISSING
    path.write_bytes(b" " * 1048577)
    assert location_lines(path) == MISSING


def test_nearby_road_ambiguity_and_distance(tmp_path):
    path = tmp_path / "roads"
    def line(name):
        return {"type": "Feature", "properties": {"name": name},
                "geometry": {"type": "LineString",
                             "coordinates": [[-79.39, 43.6532], [-79.38, 43.6532]]}}
    def roads(*names):
        path.write_text(json.dumps({"type": "FeatureCollection",
                                    "features": [line(name) for name in names]}))
        return load_roads(path)
    assert nearby(roads("Test Rd"), 43.6532, -79.3832) == "Near Test Rd • verify"
    assert nearby(roads("Test Rd"), 43.6532, -79.4) == "Road unknown"
    assert nearby(roads("A", "B"), 43.6532, -79.3832) == "Multiple roads nearby"
    assert not roads("A", "Bad\nLabel")


@pytest.mark.parametrize("size", [(320, 180), (800, 414), (1280, 662)])
def test_reveal_and_clear(tmp_path, size):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication, QLabel
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "body"
    record = _sensor_record(True, time.monotonic())
    record["payload"]["timestamp"] = time.time()
    record["payload"]["payload"]["sentence_type"] = "GGA"
    _write_snapshot(path, [record])
    panel = QtEmergencyGuide(path)
    panel.resize(*size)
    panel.show()
    app.processEvents()
    assert not panel.timer.isActive()
    panel.reveal.click()
    app.processEvents()
    assert panel.timer.isActive() and "43.65320" in panel.details[1].text()
    assert panel.width() <= size[0] and panel.height() <= size[1]
    for label in panel.findChildren(QLabel):
        if label.isVisible():
            assert label.width() >= label.sizeHint().width(), label.text()
            assert label.height() >= label.sizeHint().height(), label.text()
    path.unlink()
    panel._refresh_location()
    assert tuple(label.text() for label in panel.details) == MISSING
    panel.hide()
    assert not panel.timer.isActive() and not any(label.text() for label in panel.details)
    panel.show()
    assert not panel.reveal.isChecked() and panel.buttons["Fire"].isVisible()
    panel.close()


@pytest.mark.parametrize("quality", [0, 6, 7, 8, True])
def test_unsupported_quality(tmp_path, quality):
    record = _sensor_record(True, 10)
    record["payload"]["payload"]["fix_quality"] = quality
    assert project(tmp_path / "body", record) == MISSING


def test_road_withheld_for_uncertain_or_stale_position(tmp_path):
    path = tmp_path / "body"
    record = _sensor_record(True, 10)
    roads = (("Test Rd", -79.39, 43.6532, -79.38, 43.6532),)
    for accuracy in (10, 50):
        record["payload"]["payload"]["horizontal_accuracy_m"] = accuracy
        _write_snapshot(path, [record])
        lines = location_lines(path, roads, wall=100, monotonic=10)
        assert ("Test Rd" in lines[3]) == (accuracy == 10)
        assert "Test Rd" not in location_lines(path, roads, wall=102, monotonic=12)[3]
