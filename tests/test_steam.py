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
from velvet_interface import steam, timing
from velvet_interface.surfaces.pyqt.steam_view import SteamDialog
import csv


class SteamTests(unittest.TestCase):
    def setUp(self):
        self.ps=timing.twin()
        self.cfg=d.saved(self.ps)
        self.cfg["steam"]=steam.settings("Reverse",32,88,80)

    def test_direction(self):
        for b in timing.banks(self.cfg):
            for gear,sign in (("Forward",-1),("Reverse",1)):
                s=steam.settings(gear)
                for i in range(360):
                    angle=i+.5
                    _,x,left,right=steam.sample(b,angle,s)
                    future=d.solve(b,angle+b["phase"]+sign*.1)[2]
                    grows=future>x+b["length"]-b["radius"]
                    for opening,state in ((grows,left),(not grows,right)):
                        if state in ("Admission","Expansion"):
                            self.assertTrue(opening)
                        if state=="Compression":
                            self.assertFalse(opening)
                    self.assertNotEqual((left,right),("Admission","Admission"))

    def test_dead_centres(self):
        b=timing.banks(self.cfg)[0]
        for gear in ("Forward","Reverse"):
            s=steam.settings(gear)
            self.assertEqual(steam.sample(b,0,s)[2:],("Exhaust","Admission"))
            self.assertEqual(steam.sample(b,180,s)[2:],("Admission","Exhaust"))
        self.assertEqual(steam.sample(b,324,steam.settings())[2:],("Exhaust","Admission"))
        self.assertEqual(steam.sample(b,324,steam.settings("Reverse"))[2:],("Expansion","Compression"))

    def test_boundaries(self):
        s=steam.settings()
        self.assertEqual(steam.state(s,True,45),"Expansion")
        self.assertEqual(steam.state(s,True,90),"Exhaust")
        self.assertEqual(steam.state(s,False,15),"Compression")
        self.assertEqual(steam.state(s,False,15.01),"Exhaust")

    def test_malformed(self):
        for invalid in ({"gear":[]},{"release":32},{"compression":True},{"cutoff":0},{"other":1}):
            cfg=dict(self.cfg,steam=dict(self.cfg["steam"],**invalid))
            with self.assertRaises(ValueError):
                d.validate(cfg,self.ps)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            for gear,deg in (("Forward",359),("Reverse",1),("Neutral",1)):
                path=Path(tmp)/gear
                self.cfg["steam"]=steam.settings(gear)
                steam.save(path,self.cfg)
                with path.open(encoding="utf-8-sig") as f:
                    rows=list(csv.DictReader(f))
                self.assertEqual(len(rows),720)
                self.assertEqual(int(rows[2]["Master deg"]),deg)
                self.assertEqual(float(rows[1]["Local deg"]),90)
                if gear=="Neutral":
                    self.assertTrue(all(r["Left"]==r["Right"]=="Isolated" and not r["Time s"] for r in rows))
                else:
                    self.assertEqual(float(rows[180]["Time s"]),1)
                with self.assertRaises(FileExistsError):
                    steam.save(path,self.cfg)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog(raw=a.encode(self.ps))
        motion=MotionDialog(owner)
        v=SteamDialog(motion)
        v.resize(800,480)
        v.show()
        app.processEvents()
        self.assertEqual(v.gear.currentText(),"Reverse")
        self.assertLessEqual(v.width(),800)
        v.toggle()
        self.assertTrue(v.timer.isActive())
        v.gear.setCurrentText("Neutral")
        self.assertFalse(v.play.isEnabled())
        self.assertFalse(v.timer.isActive())
        v.fields["cutoff"].setValue(99)
        self.assertEqual(v.cfg["steam"]["cutoff"],87)
        self.assertEqual(motion.cfg["steam"]["cutoff"],32)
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
            ps=self.ps
            raw=bundle("Mechanical assembly","Motion",{a.FILE:a.encode(ps)})
            draft=store.stage("Linkage",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            revived,_=a.decode(files[a.FILE])
            self.assertEqual(d.saved(revived),self.cfg)
