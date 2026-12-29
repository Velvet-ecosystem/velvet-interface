# SPDX-License-Identifier: GPL-3.0-only
import csv
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
try:
    import numpy as np
    from PyQt5.QtWidgets import QApplication,QMessageBox
    from PyQt5.QtGui import QImage
    from velvet_interface import mechanics as m, assembly as a, drawing
    from velvet_interface.surfaces.pyqt import mechanical_tools as tools
    from velvet_interface.surfaces.pyqt.assembly_view import AssemblyDialog
except ImportError as exc:
    raise unittest.SkipTest(str(exc))

try:
    from osgeo import ogr
except ImportError:
    ogr = None


def fixture():
    rows = drawing.rebuild([("Circle",50,50,96,50),("Concentric",0,0,0,0,0,30,0),
                            ("Bolt circle",0,0,0,0,50,50,64,8,8,0)],(100,100))
    base = a.recipe("Base",rows,cuts=[1,2],parameter=8)
    top = dict(base,name="Top",parameter=4,mate=[0,-1,20])
    return a.decode(a.encode([base,top]))


class MechanicsTests(unittest.TestCase):
    def test_pins(self):
        parts,meshes=m.add_fasteners(*fixture(),1,list(range(1,9)),7,24,12,4,7.85)
        self.assertEqual(len(parts),10)
        self.assertAlmostEqual(m.clearance(parts,meshes,2),1)
        self.assertAlmostEqual(meshes[2].volume,np.pi*(3.5**2*24+6**2*4),delta=.6)
        self.assertAlmostEqual(parts[2]["position"][2],0)
        parts[1]["yaw"]=90
        parts,meshes=a.decode(a.encode(parts))
        np.testing.assert_allclose(parts[2]["position"],[40,72,0])
        with self.assertRaises(ValueError):
            m.add_fasteners(parts,meshes,1,[1],7,24,12,4,7.85)

    def test_invalid(self):
        parts,meshes=fixture()
        for args in ((9,24,12,4),(6,24,7,4),(6,-1,12,4)):
            with self.assertRaises(ValueError):
                m.add_fasteners(parts,meshes,1,[1],*args,7.85)
        for mate in ([1,0,0],[0,14,0],[-1,0,0]):
            with self.assertRaises(ValueError):
                a.decode(a.encode([parts[0],dict(parts[1],mate=mate)]))

    def test_csv(self):
        parts,meshes=fixture()
        parts[0]["name"]="=Bad"
        data = list(csv.reader(io.StringIO(m.bom(parts,meshes).decode("utf-8-sig"))))
        self.assertEqual(data[1][1],"'=Bad")
        self.assertEqual(data[2][11],"1")

    @unittest.skipUnless(ogr,"GDAL unavailable")
    def test_clash(self):
        parts,meshes=m.add_fasteners(*fixture(),1,list(range(1,9)),7,24,12,4,7.85)
        self.assertFalse(any(row[2]=="Interference" for row in m.checks(parts,meshes)))
        parts[1]["yaw"]=10
        m.resolve(parts,meshes)
        self.assertEqual(sum(t[2]=="Interference" for t in m.checks(parts,meshes)),8)

    @unittest.skipUnless(ogr,"GDAL unavailable")
    def test_shaft(self):
        parts,meshes=fixture()
        for r,expected in ((14,"Gap"),(15,"Contact"),(16,"Interference")):
            p=a.recipe("Shaft",[("Circle",20,20,20+r,20)],parameter=10)
            p["mate"]=[0,0,0]
            ps,ms=a.decode(a.encode([parts[0],p]))
            self.assertEqual(m.clearance(ps,ms,1),30-2*r)
            self.assertEqual(m.checks(ps,ms)[0][2],expected)

    @unittest.skipUnless(ogr,"GDAL unavailable")
    def test_unchecked(self):
        p=a.recipe("Torus",[("Circle",20,20,25,20)],mode="revolve",parameter=0)
        self.assertIsNone(m.slabs(p,a.rebuild(p)))
        self.assertEqual(m.compare(None,[]),("Unchecked",None))

    def test_drawing(self):
        app=QApplication.instance() or QApplication([])
        ps,ms=fixture()
        before=a.encode(ps)
        png = tools.sheet(ps,ms,18)
        self.assertEqual(QImage.fromData(png).width(),1540)
        self.assertEqual(before,a.encode(ps))
        editor=AssemblyDialog(raw=before)
        editor.listing.setCurrentRow(1)
        tools.detach(editor)
        self.assertNotIn("mate",editor.parts[1])
        self.assertEqual(editor.parts[1]["position"],[0,0,20])

    def test_library(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour unavailable")
        from velvet_interface.private_wearables import Collection
        from velvet_interface.engineering_projects import Projects,bundle,unpack
        ps,ms=m.add_fasteners(*fixture(),1,[1],7,24,12,4,7.85)
        raw=a.encode(ps)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"store"
            store=Projects(Collection(root))
            candidate=store.stage("Fixture",bundle("Mechanical assembly","",{a.FILE:raw}))
            key=store.publish(candidate,store.retrieve(candidate)[0])
            _,payload=Projects(Collection(root)).retrieve(key)
            revived,meshes=a.decode(unpack(payload)[1][a.FILE])
            self.assertEqual(revived,ps)
            self.assertEqual(m.clearance(revived,meshes,2),1)
