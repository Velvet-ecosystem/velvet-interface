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
from velvet_interface import timing as t
from velvet_interface.surfaces.pyqt.valve_view import ValveDialog
import csv


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.raw=a.encode(t.twin())
        self.ps,self.ms=a.decode(self.raw)
        self.cfg=d.saved(self.ps)

    def test_phase(self):
        for angle in range(0,360,15):
            p=d.pose(self.ps,self.ms,self.cfg,angle)
            self.assertEqual(p[5]["yaw"],(angle+90)%360)
            self.assertAlmostEqual(p[7]["position"][0],
                d.pose(self.ps,self.ms,self.cfg,angle+90)[2]["position"][0])
        self.assertAlmostEqual(t.sample(t.banks(self.cfg)[0],0)[1],36)
        self.assertAlmostEqual(t.sample(t.banks(self.cfg)[1],90)[1],0)

    def test_shift(self):
        before=d.pose(self.ps,self.ms,self.cfg,0)
        self.cfg["banks"][0]["valve"].update(x=2,y=3)
        after=d.pose(self.ps,self.ms,self.cfg,0)
        for i in range(10):
            for axis,delta in enumerate((2,3)):
                self.assertAlmostEqual(after[i]["position"][axis]-before[i]["position"][axis],
                                       delta if i in (5,6,7) else 0)

    def test_crossings(self):
        for bank,expected in zip(t.banks(self.cfg),[(131.810315,228.189685,263.62063),(300,180,120)]):
            start,end,dwell=t.events(bank)
            for x,y in zip((start,end,dwell),expected):
                self.assertAlmostEqual(x,y,5)
            for angle,state in [(start+.01,False),(start-.01,True),(end+.01,True),(end-.01,False)]:
                self.assertEqual(t.sample(bank,angle)[3],state)

    def test_invalid(self):
        for bad in (dict(phase=float("nan")),dict(rod=1),dict(valve=t.valve(threshold=6)),
                    dict(valve=t.valve("unknown")),dict(length=10)):
            cfg=d.saved(a.decode(self.raw)[0])
            cfg["banks"][0].update(bad)
            with self.assertRaises(ValueError):
                d.validate(cfg,self.ps)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"timing.csv"
            t.save(path,self.cfg)
            with path.open(encoding="utf-8-sig") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),720)
            self.assertEqual(float(rows[3]["Local deg"]),89)
            self.assertEqual(float(rows[180]["Time s"]),1)
            with self.assertRaises(FileExistsError):
                t.save(path,self.cfg)

    @unittest.skipUnless(ogr,"GDAL required")
    def test_scan(self):
        rows=list(d.scan(self.ps,self.ms,self.cfg,15))
        self.assertEqual(len(rows),24)
        self.assertFalse(any(h or u for _,h,u,contacts in rows))

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=self.raw)
        motion=MotionDialog(owner)
        v=ValveDialog(motion)
        v.resize(800,480)
        v.show()
        app.processEvents()
        v.slider.setValue(1200)
        self.assertEqual(v.phase,120)
        v.choose.setCurrentIndex(1)
        v.remove()
        self.assertEqual(len(t.banks(v.cfg)),1)
        self.assertEqual(len(t.banks(motion.cfg)),2)
        v.close()
        motion.close()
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
            ps=t.twin()
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.saved(revived),self.cfg)
