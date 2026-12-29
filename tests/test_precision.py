# SPDX-License-Identifier: GPL-3.0-only
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from velvet_interface import drawing as m

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")


class Geometry(unittest.TestCase):
    def test_bolt_circle(self):
        row = m.feature("Bolt circle",[50,50,64,8,8,0],[],(100,100))
        items = m.rebuild([row],(100,100))
        self.assertEqual(len(ET.fromstring(m.svg(items)).findall("{*}circle")),9)
        self.assertEqual(m.dxf(items).count(b"CIRCLE\r\n"),9)
        holes = [p for _, layer,p in m.primitives(row) if layer=="PROFILE"]
        self.assertEqual(len(holes),8)
        for x,y,r in holes:
            self.assertAlmostEqual(math.hypot(x-50,y-50),32)
            self.assertEqual(r,4)
        self.assertEqual(m.load(m.dump(items)),items)
        for args in ([50,50,10,8,12,0],[50,50,64,8,1,0],[1,1,64,8,8,0]):
            with self.assertRaises(ValueError):
                m.feature("Bolt circle",args,[],(100,100))

    def test_links(self):
        s = m.rebuild([("Line",0,0,10,10),("Circle",35,40,45,40),
                       ("Concentric",0,0,0,0,1,12,0),
                       ("Tangent",0,0,0,0,1,10,45)],(100,100))
        s = m.remove(s,0)
        self.assertEqual(s[2][5],0)
        s[0] = ("Circle",45,45,61,45)
        s = m.rebuild(s,(100,100))
        self.assertEqual(s[1][1:3],(45,45))
        self.assertAlmostEqual(math.dist(s[2][1:3],(45,45)),21)
        self.assertEqual(m.load(m.dump(s)),s)
        with self.assertRaises(ValueError):
            m.remove(s,0)

    def test_rotate_mirror(self):
        s = m.rebuild([("Horizontal",20,25,40,25),("Arc",50,50,60,50,90)],(100,100))
        self.assertEqual(m.transform(s,0,"Rotate",30,25,90)[0],("Vertical",30,15,30,35))
        reflected = m.transform(s,1,"Mirror Y",50,0)
        self.assertEqual(reflected[1],("Arc",50,50,50,60,90))
        with self.assertRaises(ValueError):
            m.transform(s,0,"Mirror X",0,0)

    def test_band(self):
        c,v,g = m.band(20,2,6,10.36)
        self.assertAlmostEqual(c,20*math.pi)
        self.assertAlmostEqual(v,(12**2-10**2)*math.pi*6)
        self.assertEqual(round(g,2),8.59)
        with self.assertRaises(ValueError):
            m.band(20,-1,6,10.36)

    def test_legacy(self):
        s = json.dumps(dict(format="eleanor.sketch.2",units="mm",sheet=[100,100],
                            items=[["Circle",50,50,60,50]])).encode()
        self.assertEqual(m.load(s),[("Circle",50,50,60,50)])


class PrecisionUI(unittest.TestCase):
    def setUp(self):
        try:
            from PyQt5.QtWidgets import QApplication
        except ImportError:
            self.skipTest("Qt unavailable")
        self.app = QApplication.instance() or QApplication([])

    def test_edit_and_zoom(self):
        from velvet_interface.surfaces.pyqt.drawing_board import Board, precision
        b = Board()
        with patch.object(precision.Parameters,"exec_",return_value=1):
            precision.edit(b,"Bolt circle")
            with patch.object(precision.Parameters,"values",return_value=[60,40,40,4,12,15]):
                precision.edit(b)
        self.assertEqual(b.items[0][9],12)
        b.undo.click()
        self.assertEqual(b.items[0][9],6)
        original = b.paper.transform()
        b.paper.magnify(2)
        self.assertAlmostEqual(b.paper.transform()[0],original[0]*2)
        b.paper.fit()
        self.assertEqual(original,b.paper.transform())
        b.paper.visibility("PROFILE",False)
        self.assertIsNone(m.hit(b.items,113,50,0.1,b.paper.hidden))
        b.paper.visibility("PROFILE",True)
        self.assertEqual(m.hit(b.items,113,50,0.1,b.paper.hidden),0)

    def test_density(self):
        from velvet_interface.surfaces.pyqt.drawing_board import Board, precision
        b = Board()
        d = precision.Parameters(b,"Band",[40,40,22,2,6,10.36])
        d.circumference.setValue(62.832)
        self.assertAlmostEqual(d.values()[2],20)
        self.assertIn("8.59 g",d.result_label.text())
        d.material.setCurrentText("Copper")
        self.assertEqual(d.values()[-1],8.96)
        d.fields[2].setValue(21)
        self.assertAlmostEqual(d.circumference.value(),21*math.pi,places=3)

    def test_velour(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour unavailable")
        from velvet_interface.private_wearables import Collection
        from velvet_interface.engineering_projects import Projects,bundle,unpack
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "private"
            projects = Projects(Collection(root))
            band = m.feature("Band",[42,42,20,2,6,10.36],[],(100,100))
            raw = bundle("Jewellery","Test",{"Eleanor.sketch.json":m.dump(m.Sheet([band]))})
            draft = projects.stage("Band", raw)
            key = projects.publish(draft, projects.retrieve(draft)[0])
            _,data = Projects(Collection(root)).retrieve(key)
            self.assertEqual(m.load(unpack(data)[1]["Eleanor.sketch.json"])[0],band)
