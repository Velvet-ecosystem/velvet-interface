# SPDX-License-Identifier: GPL-3.0-only
import os
from types import SimpleNamespace

import pytest

from test_gnss_live_status import _sensor_record, _write_snapshot
from test_microphone_input_live_status import _channel, _sensor_record as microphone
from velvet_interface.emergency_readiness import checks, sensor_checks, phone_check
from velvet_interface.founder_surface_launcher import build_parser


def args_for(path, *options):
    return build_parser().parse_args(["--body-snapshot", str(path), "--emergency-readiness", *options])


@pytest.mark.parametrize("state,expected", [
    ("ACTIVE", "Signal detected"), ("QUIET", "Quiet input"),
    ("DIGITAL_SILENCE", "Digital silence detected"), ("CLIPPING", "Clipping detected")])
def test_snapshot_checks(tmp_path, state, expected):
    path = tmp_path / "body"
    record = microphone([_channel("private", state, -10, -20)], 10)
    _write_snapshot(path, [_sensor_record(True, 10), record])
    assert sensor_checks(path, now=10, wall=100) == ("Fresh fix", expected)
    assert sensor_checks(path, now=11, wall=101)[0] == "Last known only"
    for now, wall in [(9, 100), (10, 99), (25, 100), (10, 115)]:
        assert "Stale" in sensor_checks(path, now=now, wall=wall)[1]
    record["payload"]["payload"]["read_only"] = False
    _write_snapshot(path, [_sensor_record(True, 10), record])
    assert sensor_checks(path, now=10, wall=100) == ("Fresh fix", "No valid report")


def test_missing_and_malformed(tmp_path):
    path = tmp_path / "body"
    for raw in (None, b"{", b"[]", b"x" * 1048577):
        if raw:
            path.write_bytes(raw)
        assert not any("Fresh" in s or "detected" in s for s in sensor_checks(path))


def test_no_live_claim_from_configuration(tmp_path):
    args = args_for(tmp_path / "missing", "--practice-voice-model", str(tmp_path / "model"))
    status = checks(None, args, True)
    assert "untested" in status[2] and "missing" in status[3]
    assert "off" in status[4] and "no dialing" in status[6]
    assert "missing" in checks(None, args, False)[2]


def test_practice_result_expires():
    args = SimpleNamespace(practice_phone=True, practice_recovery=None)
    panel = SimpleNamespace(slot=object(), last_result=("dialer_preview", 10), clock=lambda: 11)
    assert "Recent" in phone_check(panel, args)
    panel.clock = lambda: 70
    assert "unverified" in phone_check(panel, args)
    panel.slot = None
    assert "unavailable" in phone_check(panel, args)
    args.practice_recovery = "offline"
    assert phone_check(panel, args) == "Simulation only"


@pytest.mark.parametrize("combined", [False, True])
def test_small_screen_and_cleanup(tmp_path, combined):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.readiness import ReadinessGuide
    from velvet_interface.surfaces.pyqt.recovery_guide import RecoveryGuide
    from velvet_interface.surfaces.pyqt.helper_guide import HelperGuide
    from velvet_interface.surfaces.pyqt.contact_draft import ContactGuide
    from velvet_interface.surfaces.pyqt.phone_practice import PhonePractice
    from velvet_interface.surfaces.pyqt.practice_review import PracticeReview

    app = QApplication.instance() or QApplication([])
    path = tmp_path / "body"
    args = args_for(path)
    widget = None
    if combined:
        args = args_for(path, "--location-recovery", "--practice-recovery", "offline")
        gps = RecoveryGuide(path)
        contact = ContactGuide(tmp_path / "contacts", None, None, lambda: True, guide=gps)
        medical = HelperGuide(contact, tmp_path, lambda: True)
        widget = PhonePractice(medical, None, lambda: True)
        tmp_path.chmod(0o700)
        widget.review = PracticeReview(widget, tmp_path)
    view = ReadinessGuide(widget, args)
    view.resize(640, 330)
    view.show()
    app.processEvents()
    if combined:
        gps.reveal.click()
        app.processEvents()
        assert gps.timer.isActive()
        for button in (medical.launch, widget.launch, view.open_checks):
            assert button.width() >= button.sizeHint().width()
    view.open_checks.click()
    app.processEvents()
    assert view.timer.isActive() and view.back.isVisible()
    assert view.width() == 640 and view.height() == 330
    if combined:
        assert not gps.timer.isActive() and not widget.timer.isActive()
        assert view.values[5].text() == "Marker store open"
    for label in view.values:
        assert label.width() >= label.sizeHint().width()
        assert label.height() >= label.sizeHint().height()
        assert str(tmp_path) not in label.text()
    view.app_state(Qt.ApplicationInactive)
    assert not view.timer.isActive() and not any(label.text() for label in view.values)
    view.open_checks.click()
    view.back.click()
    assert view.currentIndex() == 0
    view.close()
    if combined:
        widget.review.marker.close()
