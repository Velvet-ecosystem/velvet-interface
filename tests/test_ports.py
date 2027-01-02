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
from velvet_interface import dvalve as v


class PortsTests(unittest.TestCase):
    def setUp(self):
        self.ps=timing.twin()
        self.cfg=d.saved(self.ps)
        self.cfg.update(link=link.settings(),ports=v.settings(3,2))

    def test_limits(self):
        for width,inside,lap in itertools.product((1,6),(0,3),(0,6)):
            for i in range(-100,101):
                x=i/10
                p=v.geometry(x,link.settings(lap=lap),v.settings(width,inside))
                for j,z in enumerate((-x,x)):
                    self.assertAlmostEqual(p.inlet[j],min(width,max(0,z-lap)))
                    self.assertAlmostEqual(p.exhaust[j],min(width,max(0,-z-inside)))
                    self.assertEqual(p.inlet[j]*p.exhaust[j],0)

    def test_crossings(self):
        for k in (100,50,0,-50,-100):
            s=link.settings(lever=k)
            roots=v.edges(s,v.settings())
            self.assertEqual(len(roots),8)
            for b in timing.banks(self.cfg):
                for m,a0,end,name,phase,pct in v.events(b,s,roots):
                    j="LR".index(end)
                    for offset in (-.001,.001):
                        p=v.sample(b,s,v.settings(),m+v.sense(s)*offset)[2]
                        width=(p.inlet if name in ("Admission","Cutoff") else p.exhaust)[j]
                        self.assertEqual(width>1e-9,(offset>0)==(name in ("Admission","Release")))

    def test_reversal(self):
        for k in (100,50,0):
            for i in range(360):
                b=timing.banks(self.cfg)[0]
                f=v.sample(b,link.settings(lever=k),v.settings(),i)
                r=v.sample(b,link.settings(lever=-k),v.settings(),-i)
                self.assertAlmostEqual(f[1],r[1])
                self.assertAlmostEqual(f[2].stem,r[2].stem)
                for x,y in zip(f[2].inlet,r[2].inlet):
                    self.assertAlmostEqual(x,y)

    def test_tangent_and_closed(self):
        for s in (link.settings(lap=6),link.settings(lever=0,lap=3)):
            roots=v.edges(s,v.settings())
            self.assertFalse(any(name=="Admission" for _,_,name in roots))
            b=timing.banks(self.cfg)[0]
            for i in range(360):
                self.assertTrue(set(v.sample(b,s,v.settings(),i,roots)[3])<={"Closed","Exhaust"})

    def test_invalid(self):
        for p in (None,v.settings(0),v.settings(4,-1),v.settings(True,1),dict(width=4)):
            with self.assertRaises(ValueError):
                d.validate(dict(self.cfg,ports=p),self.ps)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            for flag,n in [(True,16),(False,720)]:
                path=Path(tmp)/str(flag)
                v.save(path,self.cfg,flag)
                with path.open(encoding="utf-8-sig") as f:
                    rows=list(csv.DictReader(f))
                self.assertEqual(len(rows),n)
                with self.assertRaises(FileExistsError):
                    v.save(path,self.cfg,flag)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=a.encode(self.ps))
        motion=MotionDialog(owner)
        dlg=LinkDialog(motion)
        dlg.resize(800,480)
        dlg.show()
        dlg.switch_view()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        self.assertLessEqual(dlg.height(),480)
        dlg.portfields["width"].setValue(5)
        dlg.lever.setValue(0)
        dlg.fields["lap"].setValue(3)
        dlg.bank.setCurrentIndex(1)
        app.processEvents()
        self.assertFalse(any(row[3]=="Cutoff" for row in dlg.ports.rows))
        dlg.switch_view()
        self.assertEqual(dlg.cfg["ports"]["width"],5)
        self.assertEqual(motion.cfg["ports"]["width"],3)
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
