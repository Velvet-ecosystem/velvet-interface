# SPDX-License-Identifier: GPL-3.0-only
"""Standalone owner editor. Intentionally absent from the shared widget registry."""
import json
import os
from pathlib import Path
import sqlite3
import sys

from PyQt5.QtCore import QLockFile, Qt
from PyQt5.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from velvet_interface.private_wearables import Collection, read_plan
from velvet_interface.wearable_shelf import validate

EXAMPLES = (
    b"""{
  "kind": "velvet-flex",
  "v": 1,
  "form": {
    "kind": "velvet-form",
    "v": 1,
    "type": "ring",
    "mm": {
      "bore": 20,
      "rim": 4,
      "height": 9,
      "wall": 1
    }
  },
  "board": {
    "width": 5,
    "thickness": 0.15,
    "offset": 0.4,
    "seam": 3,
    "minimum": 6
  },
  "parts": [
    {
      "name": "Sensor",
      "position": 15,
      "length": 3,
      "width": 2,
      "height": 0.6
    },
    {
      "name": "Controller",
      "position": 48,
      "length": 4,
      "width": 4,
      "height": 0.8
    },
    {
      "name": "Connector",
      "position": 84,
      "length": 4,
      "width": 2,
      "height": 1
    }
  ]
}""",
    b"""{
  "kind": "velvet-flex",
  "v": 1,
  "form": {
    "kind": "velvet-form",
    "v": 1,
    "type": "band",
    "mm": {
      "width": 68,
      "length": 54,
      "rim": 7,
      "height": 17,
      "wall": 1.4
    }
  },
  "board": {
    "width": 9,
    "thickness": 0.15,
    "offset": 1,
    "seam": 6,
    "minimum": 15
  },
  "parts": [
    {
      "name": "Sensor",
      "position": 15,
      "length": 3,
      "width": 2,
      "height": 0.6
    },
    {
      "name": "Controller",
      "position": 48,
      "length": 4,
      "width": 4,
      "height": 0.8
    },
    {
      "name": "Connector",
      "position": 84,
      "length": 4,
      "width": 2,
      "height": 1
    }
  ]
}""",
)


class Workshop(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.resize(940, 570)
        self.setWindowTitle("Eleanor • Private engineering")
        self.setStyleSheet("""
            QWidget {background:#f8f4eb;color:#272330;font-size:14px}
            QListWidget,QTableWidget,QLineEdit {background:white;selection-background-color:#772846;
               selection-color:white;border:1px solid #d5c7b9}
            QListWidget::item {padding:8px}
            QPushButton {min-height:40px;padding:0 9px;background:#e8ded0;border-radius:6px}
            QPushButton#primary {background:#772846;color:white}
            QPushButton:disabled {background:#dedad4;color:#716960}
            QLineEdit {padding:7px}
        """)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        heading = QLabel("ELEANOR   /   Private workshop")
        heading.setStyleSheet("font-size:19px;font-weight:bold;color:#772846")
        top.addWidget(heading, 1)
        self.button(top, "Projects", self.projects).setObjectName("primary")
        self.button(top, "Experiments", self.experiments)
        self.button(top, "New ring", lambda: self.new(0))
        self.button(top, "New band", lambda: self.new(1))
        self.button(top, "Import flex plan", self.import_plan)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        left, right = QVBoxLayout(), QVBoxLayout()
        body.addLayout(left, 2)
        body.addLayout(right, 3)
        left.addWidget(QLabel("VELOUR   /   Private revisions"))
        self.listing = QListWidget()
        left.addWidget(self.listing)
        self.button(left, "Retrieve from Velour", self.retrieve)
        self.title = QLineEdit()
        self.title.setMaxLength(48)
        self.title.setPlaceholderText("Project name")
        right.addWidget(self.title)
        self.info = QLabel()
        self.info.setTextFormat(Qt.PlainText)
        self.info.setWordWrap(True)
        right.addWidget(self.info)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Field", "Value · mm unless marked"])
        self.table.verticalHeader().hide()
        self.table.setColumnWidth(0, 180)
        self.table.horizontalHeader().setStretchLastSection(True)
        right.addWidget(self.table)
        actions = QHBoxLayout()
        right.addLayout(actions)
        self.button(actions, "Save draft to Velour", self.save).setObjectName("primary")
        self.approve = self.button(actions, "Review && publish", self.publish)
        self.note = QLabel("Private collection • Publication stays local • No device control")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        root.addWidget(self.note)
        self.table.itemChanged.connect(self.changed)
        self.title.textChanged.connect(self.changed)
        self.refresh()
        self.load(EXAMPLES[0], "")
        self.dirty = False

    def button(self, layout, text, action):
        button = QPushButton(text)
        button.clicked.connect(lambda: self.run(action))
        layout.addWidget(button)
        return button

    def run(self, action):
        try:
            action()
        except (OSError, sqlite3.Error, KeyError, TypeError, ValueError, RuntimeError, OverflowError) as exc:
            self.note.setText("Check the plan and collection. " + str(exc)[:150])

    def changed(self, *_):
        self.dirty = True
        self.approve.setEnabled(False)
        self.note.setText("Unsaved edits • Changing the project name starts a new history.")

    def discard(self):
        return not self.dirty or QMessageBox.question(
            self, "Unsaved edits", "Discard the unsaved changes?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def closeEvent(self, event):
        if not self.discard():
            event.ignore()

    def refresh(self, selected=None):
        self.rows = self.store.records()
        self.listing.clear()
        for index, (key, name, version, state) in enumerate(self.rows):
            self.listing.addItem("%s  ·  %s\n%s   %s" % (name, version, state, key[-8:]))
            if key == selected:
                self.listing.setCurrentRow(index)

    def load(self, raw, title, key=None, rec=None):
        self.plan = validate(raw)
        self.key, self.rec = key, rec
        self.title.setText(title)
        self.table.setRowCount(0)
        self.fields = []
        groups = [("Form", self.plan["form"]["mm"]), ("Flex", self.plan["board"])]
        groups += [("Part %d" % i, part) for i, part in enumerate(self.plan["parts"], 1)]
        for group, values in groups:
            for field, value in values.items():
                i = len(self.fields)
                self.fields.append((values, field))
                self.table.insertRow(i)
                label = group + " · " + field + (" (%)" if field == "position" else "")
                cell = QTableWidgetItem(label)
                cell.setFlags(Qt.ItemIsEnabled)
                self.table.setItem(i, 0, cell)
                self.table.setItem(i, 1, QTableWidgetItem(str(value)))
        self.table.scrollToTop()
        self.dirty = False
        self.approve.setEnabled(bool(key and key.startswith("cand_")))
        self.info.setText(self.plan["form"]["type"].upper() + "  /  " +
                          (rec.version_label + " · " + key[-8:] if rec else "New design"))
        self.note.setText("Double-click a value to edit. Dimensions require physical verification.")

    def experiments(self):
        from .experiment_view import Notebook
        Notebook(self).exec_()

    def projects(self):
        from .project_desk import ProjectDesk
        ProjectDesk(self).exec_()

    def new(self, index):
        if self.discard():
            self.load(EXAMPLES[index], "")

    def import_plan(self):
        path, _ = QFileDialog.getOpenFileName(self, "C50 flex plan", "", "Flex plan (*.json)")
        if path:
            raw = read_plan(Path(path))
            if self.discard():
                self.load(raw, "")

    def open_key(self, key):
        rec, raw = self.store.retrieve(key)
        self.load(raw, rec.title, key, rec)
        self.refresh(key)

    def retrieve(self):
        idx = self.listing.currentRow()
        if idx >= 0 and self.discard():
            self.open_key(self.rows[idx][0])

    def save(self):
        for i, (values, field) in enumerate(self.fields):
            text = self.table.item(i, 1).text().strip()
            values[field] = text if field == "name" else float(text)
        name = self.title.text().strip()
        parent = None
        if self.rec and name == self.rec.title:
            parent = self.rec.supersedes_item_id if self.key.startswith("cand_") else self.key
        key = self.store.stage(name, json.dumps(self.plan).encode(), parent)
        self.open_key(key)
        self.note.setText("Draft saved privately. Review before publishing.")

    def publish(self):
        if self.dirty or not self.approve.isEnabled():
            return
        rec, raw = self.store.retrieve(self.key)
        if rec != self.rec:
            raise ValueError("Reload the draft before publishing.")
        box = QMessageBox(self)
        box.setWindowTitle("Publish to private Velour collection")
        box.setTextFormat(Qt.PlainText)
        box.setText("Publish %s · %s privately?\nPrevious revision: %s\n"
                    "This does not update the Founder display." %
                    (rec.title, rec.version_label, rec.supersedes_item_id or "none"))
        box.setDetailedText(json.dumps(validate(raw), indent=2) + "\nSHA-256 " + rec.sha256)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec_() == QMessageBox.Yes:
            self.open_key(self.store.publish(self.key, rec))
            self.note.setText("Published privately • " + self.key)


def main():
    os.umask(0o077)
    app = QApplication(sys.argv[:1])
    root = Path.home() / ".local/share/velvet/eleanor-private-c53"
    store = Collection(root)
    lock = QLockFile(str(root / "workshop.lock"))
    if not lock.tryLock(0):
        raise SystemExit("Private workshop already open.")
    window = Workshop(store)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
