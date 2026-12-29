# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
try:
    import numpy as np
    import scipy
    from PyQt5.QtWidgets import QApplication, QMessageBox
except ImportError as exc:
    raise unittest.SkipTest(str(exc))

from velvet_interface import assembly as a, drawing
from velvet_interface.surfaces.pyqt.assembly_view import AssemblyDialog, Inspector
from velvet_interface.surfaces.pyqt.drawing_board import Board
from velvet_interface.surfaces.pyqt.solid_view import SolidDialog


def spacer():
    rows = drawing.rebuild([("Circle",30,30,54,30),
                            ("Concentric",0,0,0,0,0,30,0)],(60,60))
    return a.recipe("Spacer",rows,cuts=[1],density=8.96,parameter=12,position=[22,22,8])


class RecipeTests(unittest.TestCase):
    def test_roundtrip(self):
        turned = a.recipe("Sleeve",[("Rectangle",10,10,12,16)], mode="revolve",parameter=0)
        parts,meshes = a.decode(a.encode([spacer(),turned]))
        self.assertEqual(parts,[spacer(),turned])
        np.testing.assert_allclose(meshes[1].size,[24,24,6])
        for mesh,width in zip(meshes,[9,2]):
            section = a.section(mesh,mesh.size[2]/2)
            walls = a.spans(section,mesh.size[1]/2)
            self.assertEqual(len(walls),2)
            np.testing.assert_allclose([b-c for c,b in walls],[width,width],atol=.001)

    def test_no_mutation(self):
        parts,meshes = a.decode(a.encode([spacer(),dict(spacer(),name="Upper",position=[22,22,20])]))
        original = a.encode(parts)
        plain = a.compose(parts,meshes)
        apart = a.compose(parts,meshes,18)
        self.assertEqual(plain.size[2],24)
        self.assertEqual(apart.size[2],42)
        self.assertAlmostEqual(plain.grams,apart.grams)
        self.assertEqual(a.encode(parts),original)

    def test_bad_recipes(self):
        for changes in [dict(density=-4),dict(profile=-1),dict(cuts=[0]),
                        dict(parameter=float("inf")),dict(position=[0,0,9000]),dict(mode="command")]:
            with self.assertRaises(ValueError):
                a.decode(a.encode([dict(spacer(),**changes)]))
        with self.assertRaises(ValueError):
            a.decode(a.encode([spacer(),spacer()]))
        with self.assertRaises(ValueError):
            a.decode(a.encode([spacer()]*13))

    def test_slice(self):
        mesh = a.rebuild(spacer())
        section = a.section(mesh,6)
        self.assertFalse(a.spans(section,49))
        self.assertEqual(len(a.spans(section,44)),1)
        with self.assertRaises(ValueError):
            a.section(mesh,12)


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.dlg = AssemblyDialog(raw=a.encode([spacer()]))

    def test_rebuild(self):
        def resize(board):
            board.commit(drawing.rebuild([board.items[0],("Concentric",0,0,0,0,0,32,0)],(60,60)))
            return 1
        with patch.object(Board,"exec_",resize):
            self.dlg.edit()
        mesh = self.dlg.meshes[0]
        self.assertEqual(a.spans(a.section(mesh,6),24),[(0,8),(40,48)])
        old = self.dlg.data()
        with self.assertRaises(ValueError):
            self.dlg.replace(0,dict(spacer(),parameter=0))
        self.assertEqual(self.dlg.data(),old)
        self.assertIs(self.dlg.meshes[0],mesh)

    def test_settings_and_section(self):
        b = Board(raw=drawing.dump(a.sketch(spacer())))
        editor = SolidDialog(b,spacer())
        self.assertEqual(editor.operation(),{k:spacer()[k] for k in editor.operation()})
        editor.param.setValue(0)
        self.assertFalse(editor.use.isEnabled())
        cut = Inspector(self.dlg,self.dlg.meshes[0])
        self.assertEqual(cut.listing.count(),2)
        self.assertIn("9.000 mm",cut.listing.item(0).text())

    def test_velour_revision(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour unavailable")
        from velvet_interface.private_wearables import Collection
        from velvet_interface.surfaces.pyqt.owner_workshop import Workshop
        from velvet_interface.surfaces.pyqt.project_desk import ProjectDesk

        def apply(dialog):
            if dialog.parts:
                dialog.replace(0,dict(spacer(),parameter=15))
            else:
                dialog.replace(0,spacer())
                dialog.replace(1,dict(spacer(),name="Upper",position=[22,22,25]))
            return 1

        with tempfile.TemporaryDirectory() as tmp, patch.object(AssemblyDialog,"exec_",apply), \
                patch.object(QMessageBox,"exec_",return_value=QMessageBox.Yes):
            root = Path(tmp).resolve()/"private"
            owner = Workshop(Collection(root))
            desk = ProjectDesk(owner)
            desk.title.setText("Test assembly")
            desk.assembly()
            desk.save()
            desk.publish()
            first = desk.key
            other = Workshop(Collection(root))
            more = ProjectDesk(other)
            more.load(first)
            more.assembly()
            more.save()
            more.publish()
            self.assertEqual(more.rec.supersedes_item_id,first)
            self.assertEqual(a.decode(more.files[a.FILE])[1][0].size[2],15)
            more.load(first)
            parts,meshes = a.decode(more.files[a.FILE])
            self.assertEqual(meshes[0].size[2],12)
            self.assertEqual(len(parts),2)
