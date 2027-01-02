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
import json
from velvet_interface import governor as g
from velvet_interface.surfaces.pyqt.governor_view import GovernorDialog


class GovernorTests(unittest.TestCase):
    def setUp(self):
        self.ps=timing.twin()
        self.cfg=d.saved(self.ps)
        self.cfg.update(link=link.settings(),ports=v.settings(),indicator=ind.settings(),
                        flywheel=w.settings(),governor=g.settings())
        self.study=ind.Study(self.cfg)

    def test_feedback(self):
        ctrl=g.Regulator(g.settings())
        for rpm in (300,0):
            for _ in range(1000):
                self.assertTrue(0<=ctrl.step(rpm,.001)<=1)
            self.assertAlmostEqual(ctrl.opening,0 if rpm else 1,4)

    def test_adapter(self):
        t=g.Throttle(self.cfg,self.study)
        for u in (0,.35,1):
            t.control.opening=u
            direct=ind.Study(dict(self.cfg,indicator=ind.settings(supply=round(100+300*u))))
            for angle in range(360):
                self.assertAlmostEqual(t.read(angle)[1],direct.read(angle)[1],9)

    def test_invalid(self):
        for k,bad in (("target",0),("lag",True),("trim",float("nan")),("gain",-1)):
            with self.assertRaises(ValueError):
                d.validate(dict(self.cfg,governor=dict(g.settings(),**{k:bad})),self.ps)

    def test_comparison(self):
        base=w.run(self.study,self.cfg["flywheel"])
        c=g.Comparison(self.cfg,self.study,base)
        self.assertEqual(len(c.openings),len(c.rows))
        self.assertEqual(c.rows[-1].state,"Still turning")
        metric="post_step_mean_absolute_error_rpm"
        self.assertLess(c.metrics(c.rows)[metric],c.metrics(c.base)[metric])
        self.assertLess(c.rows[4500].rpm,22)
        self.assertGreater(c.rows[5000].rpm,23)
        with tempfile.TemporaryDirectory() as tmp:
            report=Path(tmp)/"results.json"
            c.report(report,self.cfg)
            doc=json.loads(report.read_text())
            self.assertEqual(doc["motion"],self.cfg)
            self.assertEqual(doc["governed"],c.metrics(c.rows))
            path=Path(tmp)/"results.csv"
            c.save(path)
            with path.open(encoding="utf-8-sig") as f:
                self.assertEqual(sum(1 for _ in csv.DictReader(f)),16002)
            with self.assertRaises(FileExistsError):
                c.save(path)

    def test_overload(self):
        self.cfg["flywheel"]["after"]=5
        c=g.Comparison(self.cfg,self.study,w.run(self.study,self.cfg["flywheel"]))
        self.assertEqual(c.rows[-1].state,"Stalled")
        self.assertIsNone(c.mean(c.rows))
        self.assertIsNone(c.metrics(c.rows)["post_step_mean_absolute_error_rpm"])

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=a.encode(self.ps))
        motion=MotionDialog(owner)
        l=LinkDialog(motion)
        l.switch_view()
        pressure=IndicatorDialog(l)
        wheel=WheelDialog(pressure)
        dlg=GovernorDialog(wheel)
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        self.assertLessEqual(dlg.height(),480)
        dlg.toggle()
        dlg.fields["target"].setValue(32)
        self.assertFalse(dlg.timer.isActive())
        self.assertEqual(dlg.c.target,32)
        self.assertEqual(wheel.cfg["governor"]["target"],25)
        dlg.slider.setValue(8000)
        app.processEvents()
        for win in (dlg,wheel,pressure,l,motion):
            win.close()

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
            self.cfg["governor"]=g.settings(target=42,gain=1.5,trim=.8,lag=130)
            ps=self.ps
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.saved(revived),self.cfg)
