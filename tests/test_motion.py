# SPDX-License-Identifier: GPL-3.0-only
import math
import os
from pathlib import Path
import tempfile
import unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
try:
    from velvet_interface import assembly as a, motion as d
    import scipy
    from PyQt5.QtWidgets import QApplication
    from velvet_interface.surfaces.pyqt.motion_view import MotionDialog
    from velvet_interface.surfaces.pyqt.assembly_view import AssemblyDialog
except ImportError as exc:
    raise unittest.SkipTest(str(exc))
try:
    from osgeo import ogr
except ImportError:
    ogr=None


class Motion(unittest.TestCase):
    def test_solver(self):
        cfg=d.settings()
        self.assertAlmostEqual(d.speed(cfg),-15)
        travel=[]
        for i in range(361):
            x,y,s,angle=d.solve(cfg,i)
            self.assertAlmostEqual(math.hypot(x,y),18)
            self.assertAlmostEqual(math.hypot(s-x,y),72)
            self.assertAlmostEqual(math.sin(math.radians(angle))*72,-y)
            travel.append(s)
        self.assertAlmostEqual(max(travel)-min(travel),36)
        self.assertAlmostEqual(travel[0],travel[-1])

    def test_invalid(self):
        for cfg in (d.settings(length=18),d.settings(driver=0),d.settings(rod=0),
                    d.settings(piston=100),d.settings(radius=float("nan"))):
            with self.assertRaises(ValueError):
                d.store(d.example(),cfg)

    def test_fixed_geometry(self):
        ps,ms=a.decode(a.encode(d.example()))
        start=a.encode(ps)
        pose=d.pose(ps,ms,d.saved(ps),90)
        self.assertEqual(start,a.encode(ps))
        self.assertEqual(ps[3:],pose[3:])
        self.assertEqual(pose[0]["yaw"],90)
        self.assertAlmostEqual(pose[2]["position"][1],31)
        self.assertNotEqual(pose[1]["yaw"],0)

    @unittest.skipUnless(ogr,"GDAL required")
    def test_sweep(self):
        for stop in (False,True):
            ps,ms=a.decode(a.encode(d.example(stop)))
            results=list(d.scan(ps,ms,d.saved(ps),1))
            self.assertEqual(len(results),360)
            self.assertFalse(any(row[2] for row in results))
            flagged=[n for n,h,u,t in results if (2,5) in h]
            self.assertEqual(flagged,list(range(149,212)) if stop else [])
            self.assertFalse(any(h for n,h,u,t in results if n not in flagged))

    @unittest.skipUnless(ogr,"GDAL required")
    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        parent=AssemblyDialog(raw=a.encode(d.example(True)))
        dlg=MotionDialog(parent)
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.height(),480)
        dlg.toggle()
        self.assertTrue(dlg.timer.isActive())
        dlg.scan()
        while dlg.scanner.isActive():
            dlg.sample()
        self.assertEqual(len(dlg.results),72)
        dlg.listing.setCurrentRow(0)
        self.assertEqual(dlg.phase,150)
        self.assertEqual(dlg.hits(),[(2,5)])
        dlg.step.setCurrentIndex(0)
        self.assertFalse(dlg.results)
        dlg.close()

    def test_velour(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour required")
        from velvet_interface.private_wearables import Collection
        from velvet_interface.engineering_projects import Projects,bundle,unpack
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"private"
            store=Projects(Collection(root))
            ps=d.store(d.example(),d.settings(driver=24))
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.speed(d.saved(revived)),-20)
