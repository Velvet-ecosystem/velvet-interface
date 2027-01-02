# SPDX-License-Identifier: GPL-3.0-only
import os
import time

import pytest

pytest.importorskip("cryptography")
from test_medical_profile import PASSWORD, sample
from velvet_interface.helper_card import HelperCard
from velvet_interface.medical_profile import Vault


@pytest.fixture
def armed(tmp_path):
    tmp_path.chmod(0o700)
    vault = Vault(tmp_path, 1)
    vault.save(PASSWORD, sample())
    now = [0]
    helper = HelperCard(lambda: now[0], lambda: now[0])
    preview = vault.unlock(PASSWORD)
    code = helper.arm(preview, "Driver")
    assert preview.key is None
    return helper, code, now, vault


def test_seat_alone_and_mismatches_never_reveal(armed):
    helper, code, _, _ = armed
    wrong = "11111111" if code != "11111111" else "22222222"
    assert not helper.identify(wrong, "Driver", sample()["label"])
    assert not helper.identify(code, "Front passenger", sample()["label"])
    assert not helper.identify(code, "Driver", "unknown")
    assert helper.state == "closed"
    assert not helper.identify(code, "Driver", sample()["label"])
    assert helper.display(True) is None


def test_confirm_exactly_once(armed):
    helper, code, _, vault = armed
    assert helper.identify(code, "Driver", sample()["label"])
    assert helper.code is None and helper.label is None
    text = helper.display(True)
    assert "Synthetic allergies" in text
    for private in ("Synthetic medications", "Synthetic name", sample()["label"], code):
        assert private not in text
    assert helper.content is None
    assert not helper.display(True)
    assert not helper.identify(code, "Driver", sample()["label"])
    receipt = (vault.root / "helper-last-event").read_text()
    assert "authorized" in receipt and "Synthetic" not in receipt
    assert vault.load(PASSWORD)[0]["receipts"][-1][1] == "helper_delegated"


@pytest.mark.parametrize("reason", ["timeout", "cancel", "changed", "unknown", "denied"])
def test_deny_after_matching(armed, reason):
    helper, code, now, vault = armed
    assert helper.identify(code, "Driver", sample()["label"])
    if reason == "timeout":
        now[0] = 30
    if reason == "changed":
        profile = sample()
        profile["consent"] = False
        vault.save(PASSWORD, profile, vault.path.read_bytes())
    if reason == "cancel":
        helper.cancel()
    if reason == "unknown":
        vault.path.unlink()
    assert helper.display(reason != "denied") is None
    assert not (vault.root / "helper-last-event").exists()
    assert not helper.current()


def test_expired_trip(armed):
    helper, code, now, _ = armed
    now[0] = 7200
    assert not helper.identify(code, "Driver", sample()["label"])
    assert helper.content is None


def test_failed_receipt(armed, monkeypatch):
    helper, code, _, _ = armed
    def fail(*args):
        raise OSError()
    monkeypatch.setattr("velvet_interface.helper_card._receipt", fail)
    assert helper.identify(code, "Driver", sample()["label"])
    assert helper.display(True) is None


def test_helper_ui_without_owner_at_display(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
    from velvet_interface.surfaces.pyqt.helper_guide import HelperGuide

    tmp_path.chmod(0o700)
    vault = Vault(tmp_path, 1)
    vault.save(PASSWORD, sample())
    app = QApplication.instance() or QApplication([])
    present = [True]
    now = [0]
    panel = HelperGuide(QtEmergencyGuide(), tmp_path, lambda: present[0], lambda: now[0])
    panel.resize(800, 414)
    panel.show()
    app.processEvents()
    panel.launch.click()
    panel.secret.setText(PASSWORD)
    panel.confirm.click()
    limit = time.monotonic() + 10
    while panel.busy and time.monotonic() < limit:
        app.processEvents()
        time.sleep(.01)
    assert panel.delegate.isVisible()
    panel.delegate.click()
    panel.confirm.click()
    assert panel.stage == "prepare"
    panel.seat.setCurrentIndex(1)
    panel.confirm.click()
    code = panel.helper.code
    assert code in panel.body.toPlainText()
    panel.confirm.click()
    present[0] = False
    panel.hide()
    panel.show()
    panel.launch.click()
    assert panel.stage == "identify" and not panel.body.toPlainText().count(code)
    panel.secret.setText(code)
    panel.identity.setText(sample()["label"])
    panel.seat.setCurrentIndex(1)
    panel.confirm.click()
    assert panel.stage == "identified" and not panel.secret.text()
    assert "Synthetic" not in panel.body.toPlainText()
    panel.confirm.click()
    assert panel.stage == "identified"  # A double tap cannot disclose the card.
    now[0] += 1
    assert panel.check_access()
    panel.confirm.click()
    assert panel.stage == "display"
    assert "Synthetic allergies" in panel.body.toPlainText()
    assert "Synthetic medications" not in panel.body.toPlainText()
    now[0] += 60
    assert not panel.check_access()
    assert panel.helper.state == "closed" and not panel.body.toPlainText()
    panel.launch.click()
    assert panel.currentIndex() == 0
    panel.close()
