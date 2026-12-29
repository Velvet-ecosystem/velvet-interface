# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

from velvet_interface import drawing as m

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class SheetTests(unittest.TestCase):
    def test_legacy_and_resize(self):
        old = json.dumps(dict(format="eleanor.sketch.1", units="mm",
                              items=[["Line", 1, 1, 100, 10]])).encode()
        s = m.load(old)
        self.assertEqual(m.bounds(s), (160,100))
        with self.assertRaises(ValueError):
            m.rebuild(s,(50,50))
        s = m.rebuild(s,(300,200))
        self.assertEqual(m.bounds(m.load(m.dump(s))), (300,200))
        self.assertEqual(ET.fromstring(m.svg(s)).get("width"),"304mm")

    def test_arc_boundary(self):
        self.assertEqual(m.hit([m.shape("Arc",20,20,30,20,90)],20,30,.01),0)
        self.assertIsNone(m.hit([m.shape("Arc",20,20,30,20,90)],10,20,.01))
        with self.assertRaises(ValueError):
            m.shape("Arc",5,5,15,5,270)
        with self.assertRaises(ValueError):
            m.shape("Rounded",0,0,10,10,6)

    def test_templates(self):
        for name, count in (("Mechanical",4),("Jewellery",5)):
            items = m.template(name)
            self.assertEqual(m.load(m.dump(items)),items)
            svg = ET.fromstring(m.svg(items))
            self.assertEqual(len(svg.findall("{*}path")),count)
            self.assertEqual(m.dxf(items).count(b"\r\nARC\r\n"),count)
        labels = [vals[1] for item in items[:2] for tag, _, vals in
                  m.primitives(item,m.bounds(items),items) if tag == "text"]
        self.assertNotEqual(*labels)

    def test_link_and_reindex(self):
        s = m.remove(m.template("Mechanical"),0)
        self.assertEqual(s[-1][5:], (0,1))
        self.assertEqual(m.size(m.move(s,0,5,0)[-1]), "85")
        with self.assertRaises(ValueError):
            m.remove(s,0)
        with self.assertRaises(ValueError):
            m.move(s,1,100,0)
        with self.assertRaises(ValueError):
            m.rebuild(s+[("Spacing",0,0,0,0,1,99)],m.bounds(s))


class C56WidgetTests(unittest.TestCase):
    def setUp(self):
        try:
            from PyQt5.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PyQt5 required")
        self.app = QApplication.instance() or QApplication([])

    def test_exact_selection(self):
        from velvet_interface.surfaces.pyqt.drawing_board import Board
        for name, index, value in (("Mechanical",1,10), ("Jewellery",7,180)):
            items = m.template(name)
            b = Board(raw=m.dump(items))
            b.resize(800,480)
            b.show()
            b.pick.setCurrentIndex(index)
            self.app.processEvents()
            self.assertLessEqual(b.height(),480)
            self.assertEqual(b.extra.value(),value)
            b.apply()
            self.assertEqual(b.items,items)
            b.close()

    def test_move_and_undo(self):
        from velvet_interface.surfaces.pyqt.drawing_board import Board
        b = Board(raw=m.dump(m.template("Mechanical")))
        b.mode.setCurrentText("Select")
        b.tap(45,70)
        self.assertEqual(b.pick.currentIndex(),2)
        b.mode.setCurrentText("Move")
        b.tap(45,70)
        b.tap(50,70)
        self.assertEqual(m.size(b.items[-1]),"85")
        b.resize_sheet(240,160)
        b.undo.click()
        self.assertEqual(m.bounds(b.items),(180,120))
        b.undo.click()
        self.assertEqual(m.size(b.items[-1]),"90")
        b.close()

    def test_velour(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour required")
        from velvet_interface.private_wearables import Collection
        from velvet_interface.surfaces.pyqt.drawing_board import SKETCH
        from velvet_interface.surfaces.pyqt.owner_workshop import Workshop
        from velvet_interface.surfaces.pyqt.project_desk import ProjectDesk
        from PyQt5.QtWidgets import QMessageBox
        with TemporaryDirectory() as tmp, patch.object(QMessageBox,"exec_",return_value=QMessageBox.Yes):
            owner = Workshop(Collection(Path(tmp).resolve() / "private"))
            desk = ProjectDesk(owner)
            desk.title.setText("Plate")
            s = m.template("Mechanical")
            desk.files[SKETCH] = m.dump(s)
            desk.save()
            desk.publish()
            first = desk.key
            desk.files[SKETCH] = m.dump(m.move(s,1,5,0))
            desk.save()
            desk.publish()
            self.assertEqual(desk.rec.supersedes_item_id,first)
            self.assertEqual(m.size(m.load(desk.files[SKETCH])[-1]),"85")
            desk.load(first)
            self.assertEqual(m.load(desk.files[SKETCH]),s)
