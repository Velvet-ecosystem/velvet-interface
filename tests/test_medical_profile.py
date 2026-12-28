# SPDX-License-Identifier: GPL-3.0-only
import os
import time
from datetime import date, timedelta

import pytest

pytest.importorskip("cryptography")
from cryptography.exceptions import InvalidTag
from velvet_interface.medical_profile import FIELDS, Vault, validate

PASSWORD = "synthetic bench passphrase"


def sample():
    return {
        "label": "Private test label", "consent": True,
        "review_by": (date.today() + timedelta(days=10)).isoformat(),
        "facts": {k: {"text": "Synthetic " + k, "share": k not in ("medications", "name"),
                      "source": "Caregiver report"} for k in FIELDS},
    }


@pytest.fixture
def vault(tmp_path):
    tmp_path.chmod(0o700)
    value = Vault(tmp_path, 1)
    value.save(PASSWORD, sample())
    return value


def test_minimal_disclosure_and_receipt(vault):
    blob = vault.path.read_bytes()
    assert b"Synthetic" not in blob and b"Private test label" not in blob
    preview = vault.unlock(PASSWORD)
    assert preview.current()
    assert "Medications" not in preview.fields
    card = preview.reveal()
    assert "Private test label" not in card
    assert "Synthetic medications" not in card and "Synthetic name" not in card
    assert "Synthetic allergies" in card and "Synthetic plan" in card
    assert "Synthetic contact" in card and "Caregiver report" in card
    with pytest.raises(ValueError):
        preview.reveal()
    data, _, _ = vault.load(PASSWORD)
    assert [receipt[1] for receipt in data["receipts"]] == ["profile_saved", "card_authorized"]
    assert "Synthetic" not in str(data["receipts"])


def test_wrong_password_wrong_slot_and_tamper(vault):
    with pytest.raises(InvalidTag):
        vault.unlock(PASSWORD+"x")
    other = Vault(vault.root, 2)
    vault.path.rename(other.path)
    with pytest.raises(InvalidTag):
        other.unlock(PASSWORD)
    raw = other.path.read_bytes()
    other.path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    with pytest.raises(InvalidTag):
        other.unlock(PASSWORD)


def test_private_permissions(vault):
    vault.path.chmod(0o644)
    with pytest.raises(ValueError):
        vault.unlock(PASSWORD)
    vault.path.unlink()
    vault.path.symlink_to("other")
    with pytest.raises(OSError):
        vault.unlock(PASSWORD)


def test_suspension_and_concurrent_change(vault):
    preview = vault.unlock(PASSWORD)
    profile = sample()
    profile["consent"] = False
    before = vault.path.read_bytes()
    vault.save(PASSWORD, profile, before)
    assert not preview.current()
    with pytest.raises(ValueError):
        preview.reveal()
    with pytest.raises(ValueError):
        vault.unlock(PASSWORD)
    with pytest.raises(ValueError):
        vault.save(PASSWORD, sample(), before)
    assert vault.load(PASSWORD)[0]["version"] == 2


@pytest.mark.parametrize("mode", ["expired", "none"])
def test_ineligible(tmp_path, mode):
    tmp_path.chmod(0o700)
    vault = Vault(tmp_path, 1)
    profile = sample()
    if mode == "expired":
        profile["review_by"] = "2001-01-01"
    else:
        for fact in profile["facts"].values():
            fact["share"] = False
    vault.save(PASSWORD, profile)
    with pytest.raises(ValueError):
        vault.unlock(PASSWORD)


@pytest.mark.parametrize("field,value", [
    ("share", 1), ("text", "A\nB"), ("source", "inferred"), ("text", "a"*501), ("action", "call")
])
def test_reject_unapproved_metadata(field, value):
    profile = sample()
    profile["facts"]["name"][field] = value
    with pytest.raises(ValueError):
        validate(profile)


def test_owner_card_with_contact_guide(vault):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.contact_draft import ContactGuide
    from velvet_interface.surfaces.pyqt.medical_card import MedicalGuide
    app = QApplication.instance() or QApplication([])
    present = [False]
    now = [0]
    guide = ContactGuide(vault.root / "absent", vault.root / "gps", None, lambda: present[0])
    panel = MedicalGuide(guide, vault.root, lambda: present[0], lambda: now[0])
    panel.resize(800, 414)
    panel.show()
    app.processEvents()
    panel.launch.click()
    assert panel.currentIndex() == 0
    present[0] = True

    def unlock():
        panel.launch.click()
        panel.secret.setText(PASSWORD)
        panel.confirm.click()
        limit = time.monotonic()+10
        while panel.busy and time.monotonic() < limit:
            app.processEvents()
            time.sleep(.01)
        assert not panel.secret.text() and not panel.busy

    unlock()
    assert "Private test label" in panel.body.toPlainText()
    assert "Synthetic" not in panel.body.toPlainText()
    panel.confirm.click()
    assert "Synthetic allergies" in panel.body.toPlainText()
    assert "Private test label" not in panel.body.toPlainText()
    assert not guide.draft.text
    now[0] += 60
    assert not panel.check_access() and not panel.body.toPlainText()
    assert not panel.preview and panel.currentIndex() == 0
    unlock()
    panel.confirm.click()
    vault.path.unlink()
    assert not panel.check_access() and panel.currentIndex() == 0
    panel.launch.click()
    panel.secret.setText(PASSWORD)
    present[0] = False
    assert not panel.check_access() and not panel.secret.text()
    panel.close()


def test_cancel_during_unlock(vault):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
    from velvet_interface.surfaces.pyqt.medical_card import MedicalGuide
    app = QApplication.instance() or QApplication([])
    panel = MedicalGuide(QtEmergencyGuide(), vault.root, lambda: True)
    panel.resize(640, 330)
    panel.show()
    app.processEvents()
    panel.launch.click()
    panel.secret.setText(PASSWORD)
    panel.confirm.click()
    panel.back.click()
    deadline = time.monotonic() + 10
    while panel.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.01)
    assert not panel.busy and panel.currentIndex() == 0
    assert panel.preview is None and not panel.body.toPlainText()
    assert panel.widget(0).call.isVisible()
    panel.close()
