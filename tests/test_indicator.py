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
from velvet_interface import indicator as ind
from velvet_interface.surfaces.pyqt.indicator_view import IndicatorDialog


class IndicatorTests(unittest.TestCase):
    def setUp(self):
        self.ps=timing.twin()
        self.cfg=d.saved(self.ps)
        self.cfg.update(link=link.settings(),ports=v.settings(),indicator=ind.settings())

    def test_work(self):
        self.assertAlmostEqual(ind.work(100,10,20,0),1)
        self.assertAlmostEqual(ind.work(100,10,20,1),math.log(2))
        self.assertAlmostEqual(ind.work(100,10,20,1.2)+ind.work(100/2**1.2,20,10,1.2),0)

    def test_cycle(self):
        for lever in (100,50,0,-50,-100):
            self.cfg["link"]["lever"]=lever
            study=ind.Study(self.cfg)
            n=14400
            mean=sum(study.read((i+.5)*360/n)[1] for i in range(n))/n
            self.assertAlmostEqual(study.mean,mean,delta=.0005)
            self.assertAlmostEqual(study.power,mean*math.pi/2,delta=.001)
            self.assertEqual(study.read(0),study.read(360))
            self.assertEqual(study.work<0,lever==0)

    def test_dead_centre(self):
        study=ind.Study(self.cfg)
        c=study.cylinders[0]
        for deg in (0,180,360):
            r=c.read(deg)
            self.assertAlmostEqual(r.torque,0)
            self.assertAlmostEqual(sum(r.volumes),1.16*math.pi*12.5**2*36/1000)
        r=c.read(324)
        self.assertEqual(r.pressures,(100,400))
        self.assertAlmostEqual(r.force,-300*math.pi*12.5**2/1000)
        self.assertGreater(r.torque,0)

    def test_sealed(self):
        self.cfg["link"]=link.settings(lever=0,lap=3)
        self.cfg["ports"]=v.settings(inside=3)
        c=ind.Study(self.cfg).cylinders[0]
        self.assertEqual(c.work,0)
        for a0 in range(360):
            r=c.read(a0)
            for p,vol in zip(r.pressures,r.volumes):
                self.assertAlmostEqual(p*vol**1.2,100*(c.dead+c.swept)**1.2)

    def test_reverse(self):
        for k in (100,50):
            self.cfg["link"]["lever"]=k
            f=ind.Study(self.cfg)
            self.cfg["link"]["lever"]=-k
            r=ind.Study(self.cfg)
            self.assertAlmostEqual(f.work,r.work)
            for deg in range(360):
                self.assertAlmostEqual(f.cylinders[0].read(deg).torque,
                                       r.cylinders[0].read(-deg).torque)

    def test_limits(self):
        for key,(lo,hi) in ind.LIMITS.items():
            for bad in (True,lo-1,hi+1,float("nan")):
                with self.assertRaises(ValueError):
                    d.validate(dict(self.cfg,indicator=dict(ind.settings(),**{key:bad})),self.ps)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"indicator.csv"
            study=ind.Study(self.cfg)
            study.save(path)
            with path.open(encoding="utf-8-sig") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),720)
            self.assertAlmostEqual(float(rows[0]["Total Nm"]),
                                   sum(float(r["Torque Nm"]) for r in rows[:2]))
            self.assertEqual(float(rows[180]["Time s"]),1)
            with self.assertRaises(FileExistsError):
                study.save(path)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=a.encode(self.ps))
        motion=MotionDialog(owner)
        linkdlg=LinkDialog(motion)
        linkdlg.switch_view()
        dlg=IndicatorDialog(linkdlg)
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        self.assertLessEqual(dlg.height(),480)
        dlg.toggle()
        dlg.fields["exponent"].setValue(1.13)
        self.assertFalse(dlg.timer.isActive())
        dlg.bank.setCurrentIndex(1)
        dlg.slider.setValue(3240)
        app.processEvents()
        self.assertEqual(dlg.cfg["indicator"]["exponent"],113)
        self.assertEqual(linkdlg.cfg["indicator"]["exponent"],120)
        dlg.close()
        linkdlg.close()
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
            self.cfg["indicator"]=ind.settings(33,330,105,7,117)
            ps=self.ps
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.saved(revived),self.cfg)
