# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import time

import pytest

from test_gnss_live_status import _sensor_record, _write_snapshot
from velvet_interface.emergency_contact import ContactDraft, approved_contacts, MESSAGES

ENTRY = {"id": "trusted", "alias": "Trusted friend", "approved": True}


@pytest.fixture
def contacts(tmp_path):
    path = tmp_path / "contacts.json"
    path.write_text(json.dumps([ENTRY]))
    path.chmod(0o600)
    return path


def test_private_regular_file(contacts):
    assert approved_contacts(contacts) == {"trusted": "Trusted friend"}
    link = contacts.parent / "link"
    link.symlink_to(contacts)
    assert not approved_contacts(link)
    contacts.chmod(0o644)
    assert not approved_contacts(contacts)
    contacts.unlink()
    assert not approved_contacts(contacts)


@pytest.mark.parametrize("bad", [
    [ENTRY, ENTRY], [{**ENTRY, "approved": False}], [{**ENTRY, "approved": 1}],
    [{**ENTRY, "alias": "Wrong\nName"}], [{**ENTRY, "phone": "private"}],
    [{**ENTRY, "alias": "1234567890"}], [{**ENTRY, "id": None}], [],
])
def test_reject_invalid_lists(contacts, bad):
    contacts.write_text(json.dumps(bad))
    assert not approved_contacts(contacts)


@pytest.mark.parametrize("who", list(MESSAGES))
def test_preview_without_location(contacts, who):
    draft = ContactDraft(contacts, None, lambda: True)
    draft.review("trusted", ENTRY["alias"], who, False)
    assert draft.state == "review" and draft.text == MESSAGES[who]
    assert draft.position is None
    draft.clear()
    assert draft.alias is None and draft.text is None and not draft.practice()


def test_draft_rechecks_owner_and_alias(contacts):
    present = [True]
    draft = ContactDraft(contacts, None, lambda: present[0])
    draft.review("trusted", "Unknown", "Driver", False)
    assert draft.state == "blocked"
    draft.review("trusted", ENTRY["alias"], "Driver", False)
    present[0] = False
    assert draft.practice() is None and draft.text is None
    present[0] = True
    draft.review("trusted", ENTRY["alias"], "Driver", False)
    contacts.write_text(json.dumps([{**ENTRY, "alias": "Changed"}]))
    assert draft.poll() == "blocked" and draft.alias is None


def test_gps_consent_and_changes(contacts):
    path = contacts.parent / "body"
    draft = ContactDraft(contacts, path, lambda: True)
    record = _sensor_record(True, time.monotonic())
    record["payload"]["timestamp"] = time.time()
    _write_snapshot(path, [record])
    draft.review("trusted", ENTRY["alias"], "Driver", False)
    assert "43.65320" not in draft.text
    draft.review("trusted", ENTRY["alias"], "Driver", True)
    assert "43.65320" in draft.text
    record["payload"]["payload"]["latitude"] = 44
    _write_snapshot(path, [record])
    assert not draft.practice() and draft.state == "gps_changed"
    assert draft.text is None
    record["payload"]["timestamp"] -= 10
    _write_snapshot(path, [record])
    draft.review("trusted", ENTRY["alias"], "Driver", True)
    assert draft.state == "gps_changed" and draft.position is None


def test_expiry_and_receipts(contacts):
    now = [0]
    draft = ContactDraft(contacts, None, lambda: True, lambda: now[0])
    def review():
        draft.review("trusted", ENTRY["alias"], "Passenger", False)
    review()
    now[0] = 30
    assert not draft.practice() and draft.state == "expired"
    review()
    old = draft.practice()
    assert not draft.practice()
    assert not draft.simulate(old, "sent")
    now[0] += 10
    assert not draft.simulate(old, "delivered")
    assert draft.state == "unconfirmed"
    for result in ("failed", "delivered"):
        review()
        ticket = draft.practice()
        assert not draft.simulate(old, result)
        assert draft.simulate(ticket, result)
        assert draft.state == result and draft.alias is None
        assert not draft.simulate(ticket, result)


@pytest.mark.parametrize("gps", [False, True])
def test_screen_flow(contacts, gps):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.contact_draft import ContactGuide
    app = QApplication.instance() or QApplication([])
    panel = ContactGuide(contacts, contacts.parent / "body" if gps else None, None, lambda: True)
    panel.resize(640, 330)
    panel.show()
    app.processEvents()
    assert panel.guide.call.isVisible() and panel.launch.isVisible()
    if gps:
        panel.guide.reveal.click()
        app.processEvents()
        assert all(line.isVisible() for line in panel.guide.details)
        assert panel.launch.y() <= panel.guide.reveal.geometry().bottom()
        assert panel.launch.x() > panel.guide.reveal.geometry().right()
    panel.launch.click()
    def click(index=0):
        panel.options.itemAt(index).widget().click()
        app.processEvents()
    click()
    click(2)
    if gps:
        click()
    assert MESSAGES["Bystander"] in panel.message.text()
    assert panel.height() <= 330 and panel.width() <= 640
    click()
    click(1)
    assert "Simulated failure" in panel.message.text()
    click()
    contacts.unlink()
    panel.refresh()
    assert panel.currentIndex() == 0 and not panel.message.text()
    assert not panel.timer.isActive() and not panel.aliases
    panel.hide()
    assert panel.draft.state == "idle"


@pytest.mark.parametrize("action", ["cancel", "release", "lose_fix", "remove"])
def test_paired_contact_offer(contacts, action):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    link_type = pytest.importorskip("velvet_communications.contact_offer").ContactOffer
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.contact_draft import ContactGuide

    class Registry:
        def permits(self, key, capability):
            return True

    app = QApplication.instance() or QApplication([])
    slot = link_type("a" * 32)
    auth = b"a" * 32 + b"|" + b"b" * 64
    path = contacts.parent / "body"
    record = _sensor_record(True, time.monotonic())
    record["payload"]["timestamp"] = time.time()
    _write_snapshot(path, [record])
    panel = ContactGuide(contacts, path, None, lambda: True, link=slot)
    panel.resize(800, 414)
    panel.show()
    app.processEvents()
    panel.launch.click()
    for index in [0, 1, 1]:
        panel.options.itemAt(index).widget().click()
    assert slot.poll() == "idle"
    assert "GPS at review" in panel.message.text()
    panel.options.itemAt(0).widget().click()
    assert slot.poll() == "offered"
    status, data = slot.handle(Registry(), "draft-take", auth)
    assert status == 200 and b"A passenger" in data and b"43.65320~" in data
    if action == "cancel":
        panel.hide()
    elif action == "lose_fix":
        path.unlink()
    elif action == "remove":
        contacts.unlink()
    status, _ = slot.handle(Registry(), "draft-release", auth + b"|" + data.split(b"|")[1])
    assert (status == 200) == (action == "release")
    if action == "release":
        panel.refresh()
        assert "delivery unknown" in panel.message.text()
    panel.close()
