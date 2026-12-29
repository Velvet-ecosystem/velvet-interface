# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    import velours_library
    from PyQt5.QtWidgets import QApplication, QMessageBox, QFileDialog
except ImportError as exc:
    raise unittest.SkipTest(str(exc))

from velvet_interface.engineering_projects import CATEGORIES, bundle, unpack
from velvet_interface.private_wearables import Collection
from velvet_interface.surfaces.pyqt.owner_workshop import Workshop, EXAMPLES
from velvet_interface.surfaces.pyqt.project_desk import ProjectDesk
from velvet_interface.wearable_shelf import export


class EngineeringTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.owner = Workshop(Collection(self.dir / "private"))
        self.desk = ProjectDesk(self.owner)
        self.desk.show()
        self.app.processEvents()
        self.addCleanup(self.desk.hide)

    def test_six_revision_roundtrips(self):
        desk = self.desk
        for i, ext in enumerate(("kicad_pcb", "step", "3dm", "stl", "dxf", "svg")):
            with self.subTest(category=CATEGORIES[i]):
                desk.new()
                desk.kind.setCurrentIndex(i)
                desk.title.setText("Study %d" % i)
                desk.notes.setPlainText("Draft Ø 20 mm")
                part = self.dir / ("source." + ext)
                extra = self.dir / "parts.csv"
                part.write_bytes(bytes(range(256)))
                extra.write_bytes(b"part,quantity\nA,1\n")
                desk.attach([part, extra])
                desk.save()
                with patch.object(QMessageBox, "exec_", return_value=QMessageBox.Cancel):
                    desk.publish()
                self.assertTrue(desk.key.startswith("cand_"))
                with patch.object(QMessageBox, "exec_", return_value=QMessageBox.Yes):
                    desk.publish()
                    first = desk.key
                    desk.attachments.setCurrentRow(0)
                    desk.remove()
                    part.write_bytes(b"updated")
                    desk.attach([part])
                    desk.save()
                    desk.publish()
                self.assertEqual(desk.rec.supersedes_item_id, first)
                self.assertEqual(desk.rec.version_label, "v2")
                self.assertEqual(desk.files[part.name], b"updated")
                desk.records.setCurrentRow([r[0] for r in desk.rows].index(first))
                desk.retrieve()
                self.assertEqual(desk.rec.lifecycle_state, "superseded")
                destination = self.dir / ("old%d.zip" % i)
                with patch.object(QFileDialog, "getSaveFileName", return_value=(str(destination), "")):
                    desk.export()
                    with self.assertRaises(FileExistsError):
                        desk.export()
                doc, files = unpack(destination.read_bytes())
                self.assertEqual(doc["category"], CATEGORIES[i])
                self.assertEqual(doc["notes"], "Draft Ø 20 mm")
                self.assertEqual(files, {part.name: bytes(range(256)), extra.name: extra.read_bytes()})
        self.assertEqual(len(desk.store.records()), 12)
        self.assertFalse(self.owner.store.records())

    def test_attachment_boundary(self):
        f = self.dir / "part.step"
        f.write_bytes(b"first")
        link = self.dir / "alias.step"
        link.symlink_to(f)
        with self.assertRaises(ValueError):
            self.desk.attach([f, link])
        self.assertEqual(self.desk.files, {})
        self.desk.attach([f])
        with self.assertRaises(ValueError):
            self.desk.attach([f])
        with patch("velvet_interface.surfaces.pyqt.project_desk.MAX_BYTES", 5):
            large = self.dir / "large"
            large.write_bytes(b"x")
            with self.assertRaises(ValueError):
                self.desk.attach([large])
        self.assertEqual(self.desk.files, {"part.step": b"first"})
        for name in ("../x", "A/B", "NUL.stl", ".hidden"):
            with self.assertRaises(ValueError):
                bundle(CATEGORIES[0], "", {name: b"x"})

    def test_legacy_isolation_and_integrity(self):
        base = self.owner.store
        candidate = base.stage("Example", EXAMPLES[0])
        item = base.publish(candidate, base.retrieve(candidate)[0])
        desk = self.desk
        self.assertFalse(desk.store.records())
        raw = bundle(CATEGORIES[0], "", {"part": b"original"})
        with self.assertRaises(ValueError):
            desk.store.stage("Example", raw, item)
        draft = desk.store.stage("Example", raw)
        published = desk.store.publish(draft, desk.store.retrieve(draft)[0])
        with self.assertRaises(ValueError):
            export(base.lib, [published], self.dir)
        rec, _ = desk.store.retrieve(published)
        Path(rec.storage_path).write_bytes(raw.replace(b"original", b"tampered"))
        with self.assertRaises(ValueError):
            desk.store.retrieve(published)
        self.assertEqual(base.retrieve(item)[1], EXAMPLES[0])
