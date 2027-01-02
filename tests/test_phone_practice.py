# SPDX-License-Identifier: GPL-3.0-only
import http.client
import os
import shutil
import ssl
import subprocess
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5.QtWidgets")
pytest.importorskip("velvet_communications.temperance")
from PyQt5.QtWidgets import QApplication
from velvet_communications.device_trust import DeviceTrust
from velvet_communications.temperance import PracticeSlot
from velvet_interface.contact_link import start_link
from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide
from velvet_interface.surfaces.pyqt.phone_practice import PhonePractice


@pytest.fixture
def screen():
    app = QApplication.instance() or QApplication([])
    now, owner = [0], [True]
    slot = PracticeSlot("a"*32, clock=lambda: now[0])
    v = PhonePractice(QtEmergencyGuide(), slot, lambda: owner[0], clock=lambda: now[0])
    v.resize(640, 330)
    v.show()
    app.processEvents()
    v.launch.click()
    yield v, now, owner
    v.close()
    app.processEvents()


def unanswered(v, now):
    v.options[0].click()
    now[0] = 15
    v.refresh()
    assert not v.phone.isVisible()
    now[0] = 30
    v.refresh()
    QApplication.processEvents()
    assert v.phone.isVisible() and not v.phone.isEnabled()
    assert v.slot.poll() == "idle"
    assert v.width() == 640 and v.height() == 330
    assert v.phone.width() >= v.phone.sizeHint().width()
    now[0] += 1
    v.poll_phone()
    assert v.phone.isEnabled()


@pytest.mark.parametrize("case", ["passenger", "manual", "interrupted", "touch", "assist"])
def test_driver_only(screen, case):
    v, now, _ = screen
    v.options[{"passenger": 1, "manual": 5}.get(case, 0)].click()
    now[0] = 1
    v.refresh()
    if case == "touch":
        v.ok.click()
    if case == "assist":
        v.assist.click()
    if case != "interrupted":
        now[0] = 15
        v.refresh()
    now[0] = 30
    v.refresh()
    assert not v.phone.isVisible() and v.slot.poll() == "idle"


@pytest.mark.parametrize("exit_path", ["owner", "assist", "hide", "help", "cancel", "timeout"])
def test_pending_cleanup(screen, exit_path):
    v, now, owner = screen
    unanswered(v, now)
    v.phone.click()
    assert v.slot.poll() == "waiting"
    if exit_path == "owner":
        owner[0] = False
        v.poll_phone()
    elif exit_path == "hide":
        v.hide()
    elif exit_path == "timeout":
        now[0] += 10
        v.poll_phone()
        assert "did not collect" in v.note.text()
    else:
        getattr(v, exit_path).click()
    assert v.slot.poll() == ("timeout" if exit_path == "timeout" else "cancelled")
    assert not v.watch.isActive() and not v.phone.isVisible()


def test_expired_button(screen):
    v, now, _ = screen
    unanswered(v, now)
    now[0] = 60
    v.phone.click()
    v.poll_phone()
    assert v.slot.poll() == "idle" and v.phone.isHidden()


def test_exclusive_listener():
    from velvet_interface.founder_surface_launcher import build_parser

    parser = build_parser()
    fields = ["dir", "192.168.1.2", "8744", "cert", "key", "a"*32]
    assert parser.parse_args(["--practice-phone"] + fields).practice_phone == fields
    with pytest.raises(SystemExit):
        parser.parse_args(["--practice-phone"] + fields + ["--contact-link"] + fields)


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs temporary TLS certificate")
def test_paired_round_trip(screen, tmp_path, monkeypatch):
    from velvet_communications import pairing_host

    v, now, _ = screen
    cert, key = tmp_path / "cert", tmp_path / "key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-days", "1", "-subj", "/CN=localhost", "-addext",
                    "subjectAltName=IP:127.0.0.1", "-out", str(cert), "-keyout", str(key)],
                   check=True, stderr=subprocess.DEVNULL)
    registry = DeviceTrust(tmp_path, "founder")
    device = registry.redeem(registry.invite())
    registry.approve_status(device.device_id)
    server_type = pairing_host.PairingBench
    hosts, cleanup = [], []

    def local_only(address, *args, **kwargs):
        server = server_type(("127.0.0.1", 0), *args, **kwargs)
        hosts.append(server)
        return server

    monkeypatch.setattr(pairing_host, "PairingBench", local_only)
    signals = SimpleNamespace(aboutToQuit=SimpleNamespace(connect=cleanup.append))
    v.slot = start_link([tmp_path, "192.168.1.2", "8744", cert, key, device.device_id],
                        signals, practice=True)
    context = ssl.create_default_context(cafile=str(cert))

    def post(operation, extra=""):
        conn = http.client.HTTPSConnection(*hosts[0].server_address, context=context, timeout=3)
        try:
            conn.request("POST", "/v1/pair/founder/" + operation,
                         device.device_id + "|" + device.token + extra,
                         {"Content-Type": "text/plain"})
            response = conn.getresponse()
            return response.status, response.read().decode()
        finally:
            conn.close()

    try:
        unanswered(v, now)
        assert post("practice-take")[0] == 409
        v.phone.click()
        status, frame = post("practice-take")
        kind, identifier = frame.split("|")
        assert status == 200 and kind == "preview_only" and len(identifier) == 32
        v.poll_phone()
        assert "collected" in v.note.text()
        reply = "|" + identifier + "|dialer_preview"
        assert post("practice-reply", reply) == (200, "recorded")
        assert post("practice-reply", reply)[0] == 409
        v.poll_phone()
        assert "No call placed" in v.note.text() and v.phone.isHidden()
        assert v.court.stage == "unanswered"

        from velvet_interface.emergency_readiness import phone_check
        settings = SimpleNamespace(practice_phone=True, practice_recovery=None)
        assert phone_check(v, settings) == "Recent keypad preview"
        now[0] = 91
        assert "unverified" in phone_check(v, settings)

        # Switch to a manual handoff after the paired phone has already collected.
        v.cancel.click()
        v.launch.click()
        now[0] = 92
        v.options[0].click()
        for now[0] in (107, 122):
            v.refresh()
        now[0] = 123
        v.poll_phone()
        v.phone.click()
        status, second = post("practice-take")
        assert status == 200 and second != frame
        v.poll_phone()
        v.alternative.click()
        assert v.slot.poll() == "cancelled"
        late = "|" + second.split("|")[1] + "|dialer_preview"
        assert post("practice-reply", late)[0] == 409
        assert post("practice-take")[0] == 409
        assert "another phone" in v.question.text()
    finally:
        cleanup[0]()


@pytest.mark.parametrize("state,expected", [
    ("unconfirmed", "unconfirmed"), ("unavailable", "unavailable"),
    ("revoked", "revoked"), ("declined", "declined")])
def test_terminal_result(screen, state, expected, monkeypatch):
    v, now, _ = screen
    unanswered(v, now)
    v.phone.click()
    monkeypatch.setattr(v.slot, "poll", lambda: state)
    v.poll_phone()
    assert expected in v.note.text() and not v.watch.isActive()
    assert v.phone.isHidden() and v.assist.isEnabled() and v.help.isEnabled()
    assert v.court.stage == "unanswered"


def test_missing_listener(screen):
    v, now, _ = screen
    v.slot = None
    v.options[0].click()
    for now[0] in (15, 30):
        v.refresh()
    assert "unavailable" in v.note.text() and v.phone.isHidden()
    assert v.assist.isEnabled() and v.help.isEnabled()
