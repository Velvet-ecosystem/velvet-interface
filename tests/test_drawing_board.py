# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from velvet_interface import drawing as m
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GeometryTests(unittest.TestCase):
    def test_constraints(self):
        self.assertEqual(m.shape("Horizontal",1,2,3,5)[-1], 2)
        self.assertEqual(m.shape("Vertical",1,2,3,5)[-2], 1)
        self.assertEqual(m.shape("Square",15,25,5,23)[-1], 15)
        self.assertEqual(m.size(m.shape("Measure",1,2,4,6)), "5")
        self.assertEqual(m.size(m.shape("Circle",10,20,20,20)), "D 20")

    def test_invalid(self):
        for record in [("Line",1,2,1,2), ("Circle",1,1,5,5),
                       ("Square",1,2,150,5), ("Line",1,float("nan"),2,3),
                       ("Horizontal",1,2,4,9), ("Rectangle",2,3,2,7)]:
            with self.assertRaises(ValueError):
                m.load(m.dump([record]))
        with self.assertRaises(ValueError):
            m.load(m.dump([("Line",1,2,3,4)] * 101))

    def test_exports(self):
        items = [m.shape("Rectangle",10,12,70,30), m.shape("Circle",20,30,25,30)]
        self.assertEqual(m.load(m.dump(items)), items)
        root = ET.fromstring(m.svg(items))
        self.assertEqual(root.get("width"), "164mm")
        circle = root.find("{*}circle")
        self.assertEqual([float(circle.get(k)) for k in ("cx","cy","r")], [20,70,5])
        self.assertIn(b"PROFILE", m.dxf(items))
        self.assertIn(b"DIMENSIONS", m.dxf(items))


class BoardTests(unittest.TestCase):
    def setUp(self):
        try:
            from PyQt5.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PyQt5 required")
        self.app = QApplication.instance() or QApplication([])

    def test_taps_edit_history(self):
        from PyQt5.QtTest import QTest
        from PyQt5.QtCore import Qt, QPoint
        from velvet_interface.surfaces.pyqt.drawing_board import Board
        b = Board()
        b.resize(800,480)
        b.show()
        self.app.processEvents()
        b.tool.setCurrentText("Horizontal")
        k, left, top = b.paper.transform()
        for x,y in ((10,20),(50,45)):
            QTest.mouseClick(b.paper, Qt.LeftButton, pos=QPoint(round(left+x*k),round(top+(100-y)*k)))
        self.assertEqual(b.items,[("Horizontal",10,20,50,20)])
        b.pick.setCurrentIndex(1)
        b.values[2].setValue(60)
        b.apply_button.click()
        self.assertEqual(m.size(b.items[0]),"50")
        b.undo.click()
        self.assertEqual(m.size(b.items[0]),"40")
        b.redo.click()
        self.assertEqual(m.size(b.items[0]),"50")
        b.pick.setCurrentIndex(1)
        b.remove.click()
        self.assertFalse(b.items)
        b.close()

    def test_revision_cycle(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour required")
        from PyQt5.QtWidgets import QMessageBox
        from velvet_interface.private_wearables import Collection
        from velvet_interface.surfaces.pyqt.owner_workshop import Workshop
        from velvet_interface.surfaces.pyqt.project_desk import ProjectDesk
        from velvet_interface.surfaces.pyqt.drawing_board import Board, SKETCH

        def edit(board):
            if board.items:
                board.pick.setCurrentIndex(1)
                board.values[2].setValue(31)
                board.apply()
            else:
                board.tool.setCurrentText("Circle")
                board.tap(20,20)
                board.tap(30,20)
            board.attach()
            return board.result()

        with tempfile.TemporaryDirectory() as tmp, patch.object(Board, "exec_", edit), \
                patch.object(QMessageBox, "exec_", return_value=QMessageBox.Yes):
            root = Path(tmp).resolve() / "private"
            owner = Workshop(Collection(root))
            desk = ProjectDesk(owner)
            desk.title.setText("Bore")
            desk.draw()
            desk.save()
            desk.publish()
            first = desk.key
            owner2 = Workshop(Collection(root))
            second = ProjectDesk(owner2)
            second.load(first)
            second.draw()
            second.save()
            second.publish()
            self.assertEqual(second.rec.supersedes_item_id, first)
            self.assertEqual(m.size(m.load(second.files[SKETCH])[0]), "D 22")
            second.load(first)
            self.assertEqual(m.size(m.load(second.files[SKETCH])[0]), "D 20")
