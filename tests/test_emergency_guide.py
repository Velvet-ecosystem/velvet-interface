# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from velvet_interface.scene_system.image_scene import ImageScene
from velvet_interface.scene_system.surface_manifest import SurfaceManifestLoader

PATH = Path(__file__).resolve().parents[1] / "examples/surfaces/emergency.surface.yaml"


def scene():
    return ImageScene(SurfaceManifestLoader().load(str(PATH), require_background=True).to_scene_data())


def test_navigation_only():
    data = scene().scene_data
    assert {p["action"] for p in data["regions"]} == {
        "navigate:founder_home", "navigate:emergency"
    }


@pytest.mark.parametrize("mode", ["owner", "guest", "service", "silent", "emergency"])
@pytest.mark.parametrize("size", [(320, 240), (800, 480), (1024, 768), (1280, 720)])
def test_offline_prompts_and_cached_return(mode, size):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt5.QtWidgets")
    from PyQt5.QtWidgets import QApplication, QLabel
    from velvet_interface.surfaces.pyqt.emergency_guide import DEFAULT, GUIDES, QtEmergencyGuide
    from velvet_interface.surfaces.pyqt.image_scene_adapter import QtImageSceneWidget

    app = QApplication.instance() or QApplication([])
    room = QtImageSceneWidget(scene(), SimpleNamespace(get_dimensions=lambda: size),
                              presentation_mode=mode, widget_provider=lambda key: None)
    room.show()
    app.processEvents()
    panel = room.findChild(QtEmergencyGuide)
    assert panel.isVisible() and room.rect().contains(panel.geometry())
    scale = min(size[0] / 1920, size[1] / 1080)
    x = (size[0] - 1920 * scale) / 2 + 110 * scale
    y = (size[1] - 1080 * scale) / 2 + 48 * scale
    assert not panel.geometry().contains(int(x), int(y))
    assert room.scene.handle_click(x, y) == "navigate:founder_home"
    assert "cannot call" in panel.status.text()
    assert panel.prompt.text() == DEFAULT
    for service, button in panel.buttons.items():
        button.click()
        app.processEvents()
        assert panel.prompt.text() == GUIDES[service]
        assert sum(b.isChecked() for b in panel.buttons.values()) == 1
        for label in panel.findChildren(QLabel):
            assert label.sizeHint().width() <= label.width(), label.text()
            assert label.sizeHint().height() <= label.height(), label.text()
    button.click()
    assert panel.prompt.text() == DEFAULT
    button.click()
    room.hide()
    room.show()
    assert panel.prompt.text() == DEFAULT
    assert not any(b.isChecked() for b in panel.buttons.values())
    room.close()
