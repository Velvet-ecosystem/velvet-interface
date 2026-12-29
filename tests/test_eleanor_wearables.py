# SPDX-License-Identifier: GPL-3.0-only
import os
import unittest
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PyQt5.QtWidgets import QApplication
except ImportError:
    raise unittest.SkipTest("PyQt5 unavailable")

from velvet_interface.surfaces.pyqt.eleanor_engineering_widget import QtEleanorEngineeringWidget
from velvet_interface.surfaces.pyqt import wearable_studies as studies


class TestWearables(unittest.TestCase):
    def test_roundtrip(self):
        app = QApplication.instance() or QApplication([])
        for width, height in ((800, 480), (1024, 600), (1920, 1080)):
            bridge = Mock()
            bridge.validate.return_value = {"warnings": 1}
            bridge.coverage.return_value = {"requirements": [{"id": "REQ-001"}]}
            back = Mock()
            widget = QtEleanorEngineeringWidget(bridge, (width, height), Path("missing.png"), back)
            widget.show()
            app.processEvents()
            self.assertEqual(widget.pages.count(), 1)
            widget.wearables.click()
            app.processEvents()
            page = widget.pages.currentWidget()
            self.assertIn("20 mm bore", page.facts.toPlainText())
            page.buttons[1].click()
            app.processEvents()
            self.assertIn("68 × 54", page.facts.toPlainText())
            self.assertTrue(widget.content_frame.rect().contains(widget.back.geometry()))
            self.assertGreater(page.drawing.height(), 100)
            if studies.QSvgWidget:
                self.assertTrue(page.drawing.renderer().isValid())
            widget.back.click()
            back.assert_called_once_with()
            widget.wearables.click()
            app.processEvents()
            self.assertEqual(widget.pages.currentIndex(), 0)
            self.assertEqual(widget.coverage.item(0, 0).text(), "REQ-001")
            bridge.validate.assert_called_once_with()
            bridge.coverage.assert_called_once_with()
            widget.close()

    def test_founder_scroll_taps(self):
        from PyQt5.QtCore import QPoint, Qt
        from PyQt5.QtTest import QTest
        from PyQt5.QtWidgets import QWidget
        from velvet_interface.surfaces.pyqt.forge_workspace_widget import QtForgeWorkspaceWidget

        class Parent(QWidget):
            def mousePressEvent(self, event):
                taps.append(event.pos())

        app = QApplication.instance() or QApplication([])
        for width, height in ((800, 480), (1024, 600), (1920, 1080)):
            taps = []
            parent = Parent()
            parent.resize(width, height)
            scroll = QtForgeWorkspaceWidget("engineering_design", lambda: {})
            scroll.setParent(parent)
            scroll.setGeometry(parent.rect())
            parent.show()
            app.processEvents()

            def tap(point):
                target = parent.childAt(point) or parent
                pos = target.mapFromGlobal(parent.mapToGlobal(point))
                QTest.mouseClick(target, Qt.LeftButton, pos=pos)
                app.processEvents()

            tap(scroll.switch.geometry().center())
            self.assertTrue(scroll.study.isVisible())
            button = scroll.study.buttons[1]
            tap(button.mapTo(parent, button.rect().center()))
            self.assertIn("Wristband", scroll.study.facts.toPlainText())
            self.assertFalse(taps)
            for x in (0.07, 0.92):
                point = QPoint(int(width * x), int(height * 0.05))
                tap(point)
                self.assertEqual(taps[-1], point)
            tap(scroll.switch.geometry().center())
            self.assertTrue(scroll.content_frame.isVisible())
            self.assertEqual(len(taps), 2)
            parent.close()

    def test_manifest_navigation_and_guest_exclusion(self):
        from PyQt5.QtCore import QPoint, Qt
        from PyQt5.QtTest import QTest
        from velvet_interface.scene_system.image_scene import ImageScene
        from velvet_interface.scene_system.surface_manifest import SurfaceManifestLoader
        from velvet_interface.surfaces.pyqt.image_scene_adapter import QtImageSceneWidget
        from velvet_interface.surfaces.pyqt.builtin_widget_registry import resolve_builtin_widget

        app = QApplication.instance() or QApplication([])
        path = Path(__file__).resolve().parents[1] / "examples/surfaces/engineering_design.surface.yaml"
        manifest = SurfaceManifestLoader().load(str(path), require_background=False)
        surface = Mock()
        surface.get_dimensions.return_value = (1024, 600)
        router = Mock()

        def provider(name):
            return resolve_builtin_widget(name, eleanor_executable=Path("/missing/eleanor"),
                                          eleanor_project=Path("/missing/project"))

        for mode in ("guest", "owner", "service"):
            screen = QtImageSceneWidget(ImageScene(manifest.to_scene_data()), surface,
                                        router, provider, mode)
            screen.show()
            app.processEvents()
            if mode == "guest":
                self.assertFalse(screen._placed_widgets)
            else:
                scroll, = screen._placed_widgets
                scroll.switch.click()
                app.processEvents()
                for x, destination in ((74, "forge"), (943, "emergency")):
                    point = QPoint(x, 30)
                    target = screen.childAt(point) or screen
                    pos = target.mapFromGlobal(screen.mapToGlobal(point))
                    router.reset_mock()
                    QTest.mouseClick(target, Qt.LeftButton, pos=pos)
                    router.navigate.assert_called_once_with(destination)
            screen.close()
