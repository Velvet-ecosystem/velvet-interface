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
from velvet_interface import flywheel as w
from velvet_interface.surfaces.pyqt.wheel_view import WheelDialog


class Constant:
    direction = 1
    def __init__(self,value):
        self.value=value

    def read(self,master):
        return [],self.value


class WheelTests(unittest.TestCase):
    def setUp(self):
        self.ps=timing.twin()
        self.cfg=d.saved(self.ps)
        self.cfg.update(link=link.settings(),ports=v.settings(),indicator=ind.settings(),
                        flywheel=w.settings())
        self.study=ind.Study(self.cfg)

    def test_acceleration(self):
        s=w.settings(inertia=1,friction=0,drag=0,load=0,after=0)
        f=w.run(Constant(2),s)[-1]
        self.assertAlmostEqual(f.rpm,16*w.RPM)
        self.assertAlmostEqual(f.turns*2*math.pi,64)
        self.assertAlmostEqual(f.energy,128)
        s["inertia"]=2
        self.assertAlmostEqual(w.run(Constant(2),s)[-1].rpm,f.rpm/2)

    def test_stopping_time(self):
        s=w.settings(inertia=1,friction=1,drag=0,load=0,after=0,rpm=30)
        f=w.run(Constant(0),s)[-1]
        self.assertEqual(f.state,"Stalled")
        self.assertAlmostEqual(f.time,math.pi)
        self.assertAlmostEqual(f.turns,math.pi/4)
        self.assertEqual(f.energy,0)

    def test_breakaway(self):
        s=w.settings(load=3,after=3,drag=.01)
        self.assertEqual(w.run(self.study,s)[0].state,"No start")
        self.assertEqual(sum(w.starting_map(self.study,s)),183)
        s["rpm"]=70
        self.assertEqual(w.run(self.study,s)[-1].state,"Still turning")
        self.assertEqual(w.run(Constant(1.25),w.settings())[0].state,"No start")

    def test_step(self):
        for load,state in [(2,"Still turning"),(5,"Stalled")]:
            s=w.settings(after=load)
            rows=w.run(self.study,s)
            fine=w.run(self.study,s,2000)
            self.assertEqual(rows[3999].load,1)
            self.assertEqual(rows[4000].load,load)
            self.assertEqual(rows[-1].state,state)
            self.assertAlmostEqual(rows[-1].time,fine[-1].time,delta=.001)
            self.assertAlmostEqual(rows[-1].rpm,fine[-1].rpm,delta=.05)
            self.assertTrue(all(r.rpm>=0 for r in rows))

    def test_reverse(self):
        self.cfg["link"]["lever"]=-100
        rows=w.run(ind.Study(self.cfg),w.settings())
        self.assertGreater(rows[1].master,0)
        self.assertLess(rows[1].master,1)
        self.assertGreater(rows[-1].turns,5)

    def test_cap(self):
        last=w.run(Constant(500),w.settings())[-1]
        self.assertEqual(last.state,"Study limit")
        self.assertAlmostEqual(last.rpm,300)

    def test_invalid(self):
        for k,(lo,hi) in w.LIMITS.items():
            for bad in (True,lo-1,hi+1,float("nan")):
                with self.assertRaises(ValueError):
                    d.validate(dict(self.cfg,flywheel=dict(w.settings(),**{k:bad})),self.ps)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"shaft.csv"
            frames=w.run(self.study,w.settings(after=5))
            w.save(path,frames)
            with path.open(encoding="utf-8-sig") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),len(frames))
            self.assertEqual(rows[-1]["State"],"Stalled")
            with self.assertRaises(FileExistsError):
                w.save(path,frames)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=a.encode(self.ps))
        motion=MotionDialog(owner)
        l=LinkDialog(motion)
        l.switch_view()
        pressure=IndicatorDialog(l)
        dlg=WheelDialog(pressure)
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        self.assertLessEqual(dlg.height(),480)
        dlg.toggle()
        dlg.fields["load"].setValue(3)
        app.processEvents()
        self.assertFalse(dlg.timer.isActive())
        self.assertFalse(dlg.play.isEnabled())
        self.assertEqual(pressure.cfg["flywheel"]["load"],1)
        dlg.close()
        pressure.close()
        l.close()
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
            self.cfg["flywheel"]=w.settings(inertia=.55,rpm=42,angle=33)
            ps=self.ps
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.saved(revived),self.cfg)
