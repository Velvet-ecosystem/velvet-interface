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
    from PyQt5.QtWidgets import QApplication,QMessageBox,QFileDialog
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
from velvet_interface import components as c
from velvet_interface.surfaces.pyqt.component_view import LibraryDialog


class ComponentTests(unittest.TestCase):
    def test_catalog(self):
        ps=[]
        for k in c.CATALOG:
            s=c.spec(k)
            self.assertEqual(c.decode(c.encode(s)),s)
            p=c.part(s)
            self.assertEqual(c.current(p),s)
            mesh=a.rebuild(p)
            self.assertGreater(mesh.volume,0)
            self.assertEqual(len(mesh.stl()),84+50*len(mesh.triangles))
            ps.append(p)
        data=a.encode(ps)
        parts,meshes=a.decode(data)
        self.assertEqual(len(parts),10)
        self.assertEqual(len(m.bom(parts,meshes).decode().splitlines()),11)

    def test_dimensions(self):
        shaft=c.mesh(c.spec("Shaft"))
        np.testing.assert_allclose(shaft.size,[8,8,60])
        self.assertAlmostEqual(shaft.volume,np.pi*16*60,delta=2)
        self.assertAlmostEqual(shaft.mass(2.7),shaft.volume*.0027)
        self.assertGreater(c.mesh(c.spec("Spring")).size[2],30)
        self.assertEqual(len(c.gear_loop(c.CATALOG["Spur gear"])),96)

    def test_alignment(self):
        p=c.part(c.spec("Chain plate"))
        p.update(yaw=90,position=[0,0,0])
        ps,ms=a.decode(a.encode([p]))
        holes=m.bores(p,ms[0])
        np.testing.assert_allclose(holes,[(13,-3,4),(13,13,4)],atol=.0001)
        ps,ms=m.add_fasteners(ps,ms,0,[0,1],3.8,6,7,2,7.85)
        self.assertAlmostEqual(m.clearance(ps,ms,1),.2)

    @unittest.skipUnless(ogr,"GDAL required")
    def test_contacts(self):
        for dia,status in [(8,"Contact"),(7.5,"Interference"),(8.5,"Gap")]:
            s=c.spec("Spur gear")
            s["values"]["bore"]=dia
            p=c.part(s)
            p["yaw"]=15
            q=dict(c.part(c.spec("Shaft")),mate=[0,0,0])
            ps,ms=a.decode(a.encode([p,q]))
            self.assertEqual(m.checks(ps,ms)[0][2],status)
            self.assertAlmostEqual(m.clearance(ps,ms,1),dia-8)
        for k in ("Spring","Pulley"):
            self.assertIsNone(m.slabs(c.part(c.spec(k)),c.mesh(c.spec(k))))

    def test_invalid(self):
        for k,key,value in (("Shaft","diameter",True),("Spur gear","teeth",7),
                            ("Bearing","bore",24),("Spring","wire",5),
                            ("Headed pin","head",2),("Chain plate","bore",11),
                            ("Pulley","groove",20),("Flanged bush","lip",15)):
            s=c.spec(k)
            s["values"][key]=value
            with self.assertRaises(ValueError):
                c.encode(s)
        for raw in (b"{}",b'{"a":1,"a":2}',b" "*4097):
            with self.assertRaises(ValueError):
                c.decode(raw)

    def test_gui(self):
        app=QApplication.instance() or QApplication([])
        owner=AssemblyDialog()
        dlg=LibraryDialog(owner)
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        dlg.fields["bore"].setValue(8.2)
        dlg.insert()
        owner.replace(0,dlg.result_part)
        owner.replace(1,dict(c.part(c.spec("Shaft")),mate=[0,0,0]))
        edit=LibraryDialog(owner,0)
        edit.fields["bore"].setValue(7)
        edit.insert()
        self.assertIn("clearance",edit.status.text())
        edit.fields["bore"].setValue(8.2)
        edit.fields["outside"].setValue(30)
        edit.insert()
        owner.replace(0,edit.result_part)
        np.testing.assert_allclose(owner.parts[1]["position"],[11,11,0])
        self.assertAlmostEqual(m.clearance(owner.parts,owner.meshes,1),.2)
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/"bearing.part.json")
            with patch.object(QFileDialog,"getSaveFileName",return_value=(path,"")):
                edit.save_part()
            other=AssemblyDialog()
            fresh=LibraryDialog(other)
            with patch.object(QFileDialog,"getOpenFileName",return_value=(path,"")):
                fresh.open_part()
            fresh.insert()
            other.replace(0,fresh.result_part)
            self.assertEqual(other.parts[0]["sketch"],owner.parts[0]["sketch"])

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
            s=c.spec("Spring")
            raw=bundle("Mechanical assembly","Spring",{a.FILE:a.encode([c.part(s)]),
                                                      "spring.part.json":c.encode(s)})
            draft=store.stage("Parts",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            ps,_=a.decode(files[a.FILE])
            self.assertEqual(c.current(ps[0]),c.decode(files["spring.part.json"]))
