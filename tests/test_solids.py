# SPDX-License-Identifier: GPL-3.0-only
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
try:
    import numpy as np
    import scipy
    from PyQt5.QtCore import Qt, QPoint
    from PyQt5.QtWidgets import QApplication, QFileDialog
except ImportError as exc:
    raise unittest.SkipTest(str(exc))

from velvet_interface import drawing as d, solids as s
from velvet_interface.surfaces.pyqt.drawing_board import Board
from velvet_interface.surfaces.pyqt.solid_view import SolidDialog, raster

BAND = d.feature("Band",[24,25,20,2,6,10.36],[],(88,50))
FLANGE = d.rebuild([("Circle",50,50,96,50),
                    ("Concentric",0,0,0,0,0,30,0),
                    ("Bolt circle",0,0,0,0,50,50,64,8,8,0)],(100,100))


class SolidGeometry(unittest.TestCase):
    def close_volume(self, mesh, expected):
        self.assertLess(abs(mesh.volume/expected-1),.002)

    def test_band(self):
        mesh = s.extrude(BAND,6)
        self.close_volume(mesh,math.pi*(144-100)*6)
        self.assertAlmostEqual(mesh.mass(10.36),8.59,places=2)
        np.testing.assert_allclose(mesh.size,[24,24,6])
        self.assertEqual(len(mesh.stl()),84+50*len(mesh.triangles))

    def test_flange(self):
        mesh = s.extrude(FLANGE[0],8,FLANGE[1:])
        self.close_volume(mesh,math.pi*(46**2-15**2-8*4**2)*8)
        np.testing.assert_allclose(mesh.size,[92,92,8])
        bores = list(s.holes(FLANGE[1:]))
        self.assertEqual(len(bores),9)
        for x,y,r in bores[1:]:
            self.assertAlmostEqual(math.hypot(x-50,y-50),32)
            self.assertEqual(r,4)

    def test_corners(self):
        self.close_volume(s.extrude(("Rounded",0,0,40,20,5),4),(800-100+25*math.pi)*4)
        self.close_volume(s.extrude(("Square",0,0,20,20),4),1600)

    def test_revolve(self):
        self.close_volume(s.revolve(("Rectangle",20,1,22,7),10),math.pi*44*6)
        self.close_volume(s.revolve(("Rectangle",0,1,12,7),0),math.pi*144*6)
        self.close_volume(s.revolve(("Circle",20,15,24,15),0),2*math.pi**2*20*16)
        self.close_volume(s.revolve(("Rounded",10,10,20,20,2),0),
                          2*math.pi*15*(100-16+4*math.pi))

    def test_invalid_solids(self):
        square = ("Square",0,0,20,20)
        for cuts in [[("Circle",5,5,10,5)],[("Circle",5,5,12,5)],
                     [("Circle",8,8,11,8),("Circle",12,8,15,8)]]:
            with self.assertRaises(ValueError):
                s.extrude(square,5,cuts)
        with self.assertRaises(ValueError):
            s.extrude(square,0)
        with self.assertRaises(ValueError):
            s.revolve(FLANGE[0],50)
        with self.assertRaises(ValueError):
            s.Solid([[[0,0,0],[0,1,0],[1,0,0]]])

    def test_render(self):
        m = s.extrude(BAND,6)
        im = raster(m,240,240,0,0,1,(210,220,230))
        np.testing.assert_equal(im[120,120],[13,32,47])
        self.assertFalse(np.array_equal(im[120,210],im[120,120]))
        self.assertFalse(np.array_equal(im,raster(m,240,240,30,50,1,(210,220,230))))


class SolidUI(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])

    def test_export_and_stale_state(self):
        board = Board(raw=d.dump(FLANGE))
        dlg = SolidDialog(board)
        dlg.resize(800,480)
        dlg.show()
        self.app.processEvents()
        self.assertLessEqual(dlg.height(),480)
        for i in range(dlg.cuts.count()):
            dlg.cuts.item(i).setCheckState(Qt.Checked)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/"part.stl"
            with patch.object(QFileDialog,"getSaveFileName",return_value=(str(target),"")):
                dlg.export()
                self.assertEqual(target.read_bytes(),dlg.view.mesh.stl())
                dlg.param.setValue(0)
                self.assertIsNone(dlg.view.mesh)
                self.assertFalse(dlg.save.isEnabled())
                dlg.param.setValue(2)
                dlg.export()
                self.assertNotEqual(target.read_bytes(),dlg.view.mesh.stl())
        dlg.close()

    def test_empty(self):
        b = Board()
        dlg = SolidDialog(b)
        self.assertFalse(dlg.save.isEnabled())
        self.assertIsNone(dlg.view.mesh)
        dlg.close()

    def test_velour_stl_and_source(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour unavailable")
        from velvet_interface.surfaces.pyqt.project_desk import ProjectDesk
        from velvet_interface.surfaces.pyqt.owner_workshop import Workshop
        from velvet_interface.private_wearables import Collection
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder).resolve()
            root = directory/"private"
            owner = Workshop(Collection(root))
            desk = ProjectDesk(owner)
            desk.title.setText("Flange")
            desk.kind.setCurrentText("Mechanical assembly")
            sketch = directory/"Eleanor.sketch.json"
            sketch.write_bytes(d.dump(FLANGE))
            target = directory/"Flange.stl"
            target.write_bytes(s.extrude(FLANGE[0],8,FLANGE[1:]).stl())
            desk.attach([sketch,target])
            desk.save()
            key = desk.key
            other = Workshop(Collection(root))
            reopened = ProjectDesk(other)
            reopened.load(key)
            self.assertEqual(reopened.files[target.name],target.read_bytes())
            self.assertEqual(d.load(reopened.files[sketch.name]),FLANGE)
