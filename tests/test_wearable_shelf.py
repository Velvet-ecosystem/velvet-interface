# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from velvet_interface.wearable_shelf import SOURCE, export, read_shelf, validate

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def plan(bore):
    mm = dict(bore=bore, height=9, wall=1, rim=4)
    form = dict(kind="velvet-form", type="ring", mm=mm, v=1)
    board = dict(width=5, thickness=.15, seam=3, offset=.4, minimum=6)
    parts = [dict(name="Sensor", position=15, length=3, width=2, height=.6)]
    return json.dumps(dict(kind="velvet-flex", v=1, form=form, board=board, parts=parts)).encode()


class ShelfTests(unittest.TestCase):
    def test_limits(self):
        for bad in (plan(200), plan(True), plan(20).replace(b"Sensor", b"<img>"),
                    plan(20) + b" " * 8192, b'{"v":1,"v":2}', plan(float("nan"))):
            with self.assertRaises(ValueError):
                validate(bad)

    def test_velour_roundtrip(self):
        try:
            from velours_library.catalog import Library
            from PyQt5.QtWidgets import QApplication
        except ImportError as error:
            self.skipTest(str(error))
        from velvet_interface.surfaces.pyqt.wearable_studies import WearableStudies
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            lib = Library(directory / "lib")
            path = directory / "design.json"
            path.write_bytes(plan(20))
            draft = lib.stage(path, title="First", source=SOURCE, version_label="v1")
            with self.assertRaises(ValueError):
                export(lib, [draft.candidate_id], directory)
            old = lib.publish(draft.candidate_id)
            path.write_bytes(plan(21))
            new = lib.add(path, title="First", source=SOURCE, version_label="v2",
                          supersedes_item_id=old.item_id)
            path.write_bytes(plan(22))
            second = lib.add(path, title="Second", source=SOURCE, version_label="v1")
            other = lib.add(path, title="Other", source="unrelated", version_label="v1")
            ids = [new.item_id, old.item_id, second.item_id]
            shelf = export(lib, ids, directory)
            original = shelf.read_bytes()
            with self.assertRaises(ValueError):
                export(lib, [other.item_id], directory)
            self.assertEqual(original, shelf.read_bytes())
            self.assertNotIn(b"Other", original)
            with patch.dict(os.environ, {"VELVET_VELOUR_WEARABLE_SHELF": str(shelf)}):
                page = WearableStudies()
                page.resize(510, 280)
                page.show()
                page.buttons[2].click()
                app.processEvents()
                self.assertEqual(page.records.count(), 3)
                self.assertIn(old.item_id, page.facts.toPlainText())
                page.records.setCurrentRow(1)
                self.assertIn("superseded", page.facts.toPlainText())
                page.records.setCurrentRow(2)
                self.assertIn("bore 22", page.facts.toPlainText())
                shelf.write_bytes(original.replace(new.sha256.encode(), b"0" * 64))
                page.buttons[2].click()
                self.assertEqual(page.records.count(), 0)
                self.assertIn("invalid", page.facts.toPlainText())
                shelf.unlink()
                page.buttons[2].click()
                self.assertIn("unavailable", page.facts.toPlainText())
                page.buttons[0].click()
                self.assertIn("20 mm", page.facts.toPlainText())
                page.close()
            Path(new.storage_path).write_bytes(plan(19))
            with self.assertRaises(ValueError):
                export(lib, ids, directory)
            self.assertEqual(read_shelf(export(lib, [], directory))["records"], [])
