# SPDX-License-Identifier: GPL-3.0-only
import os

import pytest

from velvet_interface.emergency_handoff import Handoff, OUTCOMES, REPLY, REQUEST


def reply(request, result="dialer_preview"):
    return {"schema": REPLY, "id": request["id"], "result": result}


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_single_use_preview(outcome):
    session = Handoff()
    request = session.start()
    assert request == {"schema": REQUEST, "id": session.request_id, "action": "preview_only"}
    assert session.start() is None
    assert session.receive(reply(request, outcome))
    assert session.state == outcome
    assert session.request_id is None
    assert not session.receive(reply(request))


@pytest.mark.parametrize("bad", [
    {"schema": REQUEST}, {"id": "unrelated"}, {"result": "connected"},
    {"result": "sent"}, {"result": "dispatch"}, {"result": []}, {"number": "test"},
])
def test_invalid_replies_cannot_advance(bad):
    session = Handoff()
    request = session.start()
    assert not session.receive(None)
    assert not session.receive({**reply(request), **bad})
    assert session.state == "waiting"


def test_expiry_even_when_event_loop_delayed():
    now = [5.0]
    session = Handoff(lambda: now[0])
    first = session.start()
    now[0] += 10
    assert not session.receive(reply(first))
    assert session.state == "timeout"
    second = session.start()
    assert not session.receive(reply(first))
    session.cancel()
    assert session.state == "cancelled"
    assert not session.receive(reply(second))


def test_bench_controls_and_cleanup():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.emergency_bench import EmergencyBench
    from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide

    app = QApplication.instance() or QApplication([])
    bench = EmergencyBench()
    bench.resize(800, 480)
    bench.show()
    app.processEvents()
    guide = bench.findChild(QtEmergencyGuide)
    assert "Do not dial" in guide.call.text()
    guide.buttons["Fire"].click()
    assert bench.request is None
    for outcome, button in bench.responses.items():
        bench.start_button.click()
        assert bench.timer.isActive()
        assert "Fire" not in str(bench.request)
        button.click()
        assert bench.session.state == outcome
        assert not bench.timer.isActive()
        assert "No call placed" in bench.banner.text()
        assert "cannot call" in guide.status.text()
    bench.start_button.click()
    bench.start_button.click()
    assert bench.session.state == "cancelled"
    bench.start_button.click()
    bench.session.deadline = 0
    bench.refresh()
    assert bench.session.state == "timeout"
    bench.start_button.click()
    bench.hide()
    assert bench.request is None and not bench.timer.isActive()
    assert bench.session.state == "idle"
    bench.close()
