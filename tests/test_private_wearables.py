# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    import velours_library
    from PyQt5.QtWidgets import QApplication, QMessageBox
    from PyQt5.QtCore import QTimer
except ImportError as exc:
    raise unittest.SkipTest(str(exc))

from velvet_interface.private_wearables import Collection
from velvet_interface.surfaces.pyqt.owner_workshop import EXAMPLES, Workshop
from velvet_interface.wearable_shelf import export, read_shelf


class PrivateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name).resolve()
        self.store = Collection(self.path / "private")

    def test_access(self):
        shared = self.path / "shared"
        shared.mkdir()
        shared.chmod(0o755)
        with self.assertRaises(ValueError):
            Collection(shared)
        link = self.path / "link"
        link.symlink_to(self.store.lib.root)
        with self.assertRaises(ValueError):
            Collection(link)
        with self.assertRaises(ValueError):
            self.store.stage("Ring", b"{}")
        self.assertEqual(self.store.records(), [])

    def test_tamper_and_conflict(self):
        draft = self.store.stage("Band", EXAMPLES[1])
        rec, _ = self.store.retrieve(draft)
        first = self.store.publish(draft, rec)
        one, two = [self.store.stage("Band", EXAMPLES[1], first) for _ in range(2)]
        second = self.store.publish(one, self.store.retrieve(one)[0])
        with self.assertRaises(ValueError):
            self.store.publish(two, self.store.retrieve(two)[0])
        with self.assertRaises(ValueError):
            self.store.stage("Band", EXAMPLES[1], first)
        rec, _ = self.store.retrieve(two)
        Path(rec.staged_path).write_bytes(EXAMPLES[0])
        with self.assertRaises(ValueError):
            self.store.retrieve(two)
        self.assertEqual(self.store.retrieve(second)[0].supersedes_item_id, first)

    def test_owner_roundtrip(self):
        app = QApplication.instance() or QApplication([])
        w = Workshop(self.store)
        w.resize(800, 480)
        w.show()
        app.processEvents()
        w.title.setText("Ring")
        w.save()
        draft = w.key
        self.assertFalse(self.store.lib.list_items())
        self.assertTrue(w.approve.isEnabled())
        QTimer.singleShot(0, lambda: app.activeModalWidget().reject())
        w.approve.click()
        self.assertFalse(self.store.lib.list_items())
        w.close()
        w = Workshop(Collection(self.store.lib.root))
        w.show()
        w.listing.setCurrentRow(0)
        w.retrieve()
        self.assertEqual(w.key, draft)
        def accept():
            box = app.activeModalWidget()
            box.button(QMessageBox.Yes).click()
        QTimer.singleShot(0, accept)
        w.approve.click()
        first = w.key
        self.assertTrue(first.startswith("lib_"))
        w.table.item(0, 1).setText("21")
        w.save()
        self.assertEqual(w.rec.version_label, "v2")
        self.assertEqual(w.rec.supersedes_item_id, first)
        with patch.object(QMessageBox, "exec_", return_value=QMessageBox.Yes):
            w.publish()
        current = w.key
        w.open_key(first)
        self.assertEqual(w.rec.lifecycle_state, "superseded")
        self.assertEqual(float(w.table.item(0, 1).text()), 20)
        w.open_key(current)
        self.assertEqual(float(w.table.item(0, 1).text()), 21)
        self.assertEqual(len(read_shelf(export(w.store.lib, [current], self.path))["records"]), 1)
        w.close()
