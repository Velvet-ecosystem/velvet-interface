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
import csv
import itertools
from velvet_interface import timing,stephenson as link
from velvet_interface.surfaces.pyqt.link_view import LinkDialog


def distance(p,q):
    return math.hypot(p[0]-q[0],p[1]-q[1])


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.ps=timing.twin()
        self.cfg=d.saved(self.ps)
        self.cfg["link"]=link.settings(lever=-63)

    def test_rigidity(self):
        for t,adv,r,span,k in itertools.product((2,7),(0,30),(100,160),(36,48),(-100,-50,0,50,100)):
            s=link.settings(t,adv,r,span,lever=k)
            for a0 in range(360):
                p=link.solve(s,a0)
                self.assertAlmostEqual(distance(p.forward,p.top),r,9)
                self.assertAlmostEqual(distance(p.reverse,p.bottom),r,9)
                self.assertAlmostEqual(distance(p.top,p.bottom),span,9)
                self.assertAlmostEqual(distance(p.die,list(link.arc(s,p))[20-k//5]),0,9)
                self.assertEqual(p.die[1],0)
                self.assertFalse(p.left and p.right)

    def test_full_gear(self):
        for a0 in range(360):
            p=link.solve(link.settings(),a0)
            r=link.solve(link.settings(lever=-100),-a0)
            self.assertAlmostEqual(distance(p.top,p.die),0,9)
            self.assertAlmostEqual(distance(r.bottom,r.die),0,9)
            self.assertAlmostEqual(p.displacement,r.displacement,9)
            self.assertAlmostEqual(p.die[0],p.forward[0]+math.sqrt(120**2-p.forward[1]**2),9)

    def test_reduction(self):
        for k,expected in [(100,12),(50,7.145623),(0,4.481501)]:
            x=[link.solve(link.settings(lever=k),i).displacement for i in range(360)]
            self.assertAlmostEqual(max(x)-min(x),expected,5)

    def test_invalid(self):
        for key,(lo,hi) in link.LIMITS.items():
            for v in (lo-1,hi+1,True,float("nan")):
                with self.assertRaises(ValueError):
                    d.validate(dict(self.cfg,link=dict(link.settings(),**{key:v})),self.ps)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"Link.csv"
            link.save(path,self.cfg)
            with path.open(encoding="utf-8-sig") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),720)
            self.assertEqual(float(rows[1]["Local deg"]),90)
            self.assertEqual(rows[1]["Valve mm"],rows[180]["Valve mm"])
            with self.assertRaises(FileExistsError):
                link.save(path,self.cfg)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=a.encode(self.ps))
        motion=MotionDialog(owner)
        dlg=LinkDialog(motion)
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        self.assertEqual(dlg.lever.value(),-63)
        dlg.toggle()
        dlg.lever.setValue(0)
        self.assertFalse(dlg.timer.isActive())
        self.assertEqual(motion.cfg["link"]["lever"],-63)
        dlg.bank.setCurrentIndex(1)
        dlg.fields["throw"].setValue(7)
        app.processEvents()
        self.assertEqual(dlg.cfg["link"]["throw"],7)
        dlg.close()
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
            ps=self.ps
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.saved(revived),self.cfg)
