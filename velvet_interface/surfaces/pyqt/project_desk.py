# SPDX-License-Identifier: GPL-3.0-only
"""Engineering projects in the private owner workshop only."""
from pathlib import Path
import sqlite3

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from velvet_interface.engineering_projects import (
    CATEGORIES, MAX_BYTES, MAX_FILES, Projects, bundle, check, filename, unpack,
)


class ProjectDesk(QDialog):
    def __init__(self, workshop):
        super().__init__(workshop)
        self.store = Projects(workshop.store)
        self.setWindowTitle("Eleanor • Engineering projects")
        self.resize(920, 560)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        heading = QLabel("VELOUR   /   Engineering projects")
        heading.setStyleSheet("font-size:20px;font-weight:bold;color:#772846")
        top.addWidget(heading, 1)
        self.button(top, "Drawing board", self.draw).setObjectName("primary")
        self.button(top, "Assembly", self.assembly)
        self.button(top, "Circuits", self.circuit)
        self.button(top, "New project", self.new)
        self.button(top, "Back", self.reject)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        left, right = QVBoxLayout(), QVBoxLayout()
        body.addLayout(left, 2)
        body.addLayout(right, 3)
        self.records = QListWidget()
        left.addWidget(self.records)
        self.button(left, "Retrieve from Velour", self.retrieve)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Project name")
        self.title.setMaxLength(48)
        self.kind = QComboBox()
        self.kind.addItems(CATEGORIES)
        self.kind.setMinimumHeight(36)
        right.addWidget(self.title)
        right.addWidget(self.kind)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Revision notes, dimensions, materials and checks")
        right.addWidget(self.notes, 2)
        self.attachments = QListWidget()
        right.addWidget(self.attachments, 3)
        row = QHBoxLayout()
        right.addLayout(row)
        self.button(row, "Add files", self.add)
        self.button(row, "Remove", self.remove)
        self.button(row, "Export ZIP", self.export)
        actions = QHBoxLayout()
        right.addLayout(actions)
        self.button(actions, "Save draft", self.save).setObjectName("primary")
        self.approve = self.button(actions, "Review && publish", self.publish)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.title.textChanged.connect(self.changed)
        self.kind.currentIndexChanged.connect(self.changed)
        self.notes.textChanged.connect(self.changed)
        self.dirty = False
        self.new()

    def button(self, layout, title, action):
        button = QPushButton(title)
        button.clicked.connect(lambda: self.run(action))
        layout.addWidget(button)
        return button

    def run(self, action):
        try:
            action()
        except (ValueError, KeyError, OSError, RuntimeError, sqlite3.Error, TypeError) as exc:
            self.status.setText("Check project • " + str(exc)[:180])

    def changed(self, *_):
        self.dirty = True
        self.approve.setEnabled(False)
        self.status.setText("Unsaved • Changing the project name starts a new history.")

    def discard(self):
        return not self.dirty or QMessageBox.question(
            self, "Unsaved changes", "Discard these changes?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def reject(self):
        if self.discard():
            super().reject()

    def new(self):
        if self.discard():
            self.load(None)

    def load(self, key):
        rec, files = None, {}
        doc = dict(category=CATEGORIES[0], notes="")
        if key:
            rec, raw = self.store.retrieve(key)
            doc, files = unpack(raw)
        self.key, self.rec, self.files = key, rec, files
        self.title.setText(rec.title if rec else "")
        self.kind.setCurrentText(doc["category"])
        self.notes.setPlainText(doc["notes"])
        self.render_files()
        self.rows = self.store.records()
        self.records.clear()
        for i, (uid, title, version, state) in enumerate(self.rows):
            self.records.addItem("%s · %s\n%s   %s" % (title, version, state, uid[-8:]))
            if uid == key:
                self.records.setCurrentRow(i)
        self.approve.setEnabled(bool(key and key.startswith("cand_")))
        self.dirty = False
        self.status.setText((rec.version_label + " • " + key) if key else
                            "Private • Attach original files. No device control or fabrication.")

    def retrieve(self):
        index = self.records.currentRow()
        if index >= 0 and self.discard():
            self.load(self.rows[index][0])

    def render_files(self):
        self.attachments.clear()
        for name, data in self.files.items():
            self.attachments.addItem("%s   ·   %s bytes" % (name, format(len(data), ",")))

    def circuit(self):
        from .circuit_view import CircuitDialog
        from velvet_interface.circuits import FILE
        from velvet_interface.engineering_projects import metadata
        editor = CircuitDialog(self,self.files.get(FILE))
        try:
            if editor.exec_()==QDialog.Accepted:
                files = dict(self.files)
                files[FILE] = editor.data()
                metadata(self.kind.currentText(),self.notes.toPlainText(),files)
                self.files = files
                self.render_files()
                self.changed()
                self.status.setText("Circuit attached. Save draft to store it in Velour.")
        finally:
            editor.deleteLater()

    def assembly(self):
        try:
            from .assembly_view import AssemblyDialog
            from velvet_interface.assembly import FILE
            from velvet_interface.engineering_projects import metadata
        except ImportError:
            self.status.setText("Install NumPy and SciPy to open assemblies.")
            return
        editor = AssemblyDialog(self, self.files.get(FILE))
        try:
            if editor.exec_() != QDialog.Accepted:
                return
            files = dict(self.files)
            files[FILE] = editor.data()
            metadata(self.kind.currentText(), self.notes.toPlainText(), files)
            self.files = files
            self.render_files()
            self.changed()
            self.status.setText("Assembly attached. Choose Save draft to store it in Velour.")
        finally:
            editor.deleteLater()

    def draw(self):
        from .drawing_board import Board, SKETCH
        from velvet_interface.drawing import dump
        editor = Board(self, self.files.get(SKETCH))
        if editor.exec_() == QDialog.Accepted:
            files = dict(self.files)
            files[SKETCH] = dump(editor.items)
            from velvet_interface.engineering_projects import metadata
            metadata(self.kind.currentText(), self.notes.toPlainText(), files)
            self.files = files
            self.render_files()
            self.changed()
            self.status.setText("Sketch attached. Save draft to keep it in Velour.")

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Attach design files")
        if paths:
            self.attach([Path(p) for p in paths])

    def attach(self, paths):
        files = self.files.copy()
        for path in paths:
            filename(path.name)
            check(path.is_file() and not path.is_symlink(), "Choose regular files.")
            check(len(files) < MAX_FILES, "Maximum 32 attachments.")
            check(path.name.casefold() not in {n.casefold() for n in files},
                  "Name already present. Remove the old attachment before replacing it.")
            remaining = MAX_BYTES - sum(map(len, files.values()))
            with path.open("rb") as stream:
                data = stream.read(remaining + 1)
            check(len(data) <= remaining, "Attachments exceed 32 MiB.")
            files[path.name] = data
        self.files = files
        self.render_files()
        self.changed()

    def remove(self):
        i = self.attachments.currentRow()
        if i >= 0:
            del self.files[list(self.files)[i]]
            self.render_files()
            self.changed()

    def save(self):
        name = self.title.text().strip()
        parent = None
        if self.rec and self.rec.title == name:
            parent = self.rec.supersedes_item_id if self.key.startswith("cand_") else self.key
        raw = bundle(self.kind.currentText(), self.notes.toPlainText(), self.files)
        self.load(self.store.stage(name, raw, parent))

    def publish(self):
        if self.dirty or not self.approve.isEnabled():
            return
        rec, raw = self.store.retrieve(self.key)
        check(self.rec == rec, "Reload the draft first.")
        doc, _ = unpack(raw)
        box = QMessageBox(self)
        box.setWindowTitle("Review private publication")
        box.setTextFormat(Qt.PlainText)
        box.setText("Publish %s · %s privately?\n%s · %d files\nPrevious revision: %s" %
                    (rec.title, rec.version_label, doc["category"], len(doc["files"]),
                     rec.supersedes_item_id or "none"))
        box.setDetailedText(doc["notes"] + "\n" + "\n".join(
            entry["name"] + "  " + entry["sha256"] for entry in doc["files"]))
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec_() == QMessageBox.Yes:
            self.load(self.store.publish(self.key, rec))

    def export(self):
        check(self.key and not self.dirty, "Save or retrieve a revision first.")
        rec, raw = self.store.retrieve(self.key)
        check(rec == self.rec, "Reload before exporting.")
        path, _ = QFileDialog.getSaveFileName(
            self, "Copy private project outside Velour", rec.title + "-" + rec.version_label + ".zip",
            "Project archive (*.zip)")
        if path:
            with Path(path).open("xb") as stream:
                stream.write(raw)
            self.status.setText("Exported private copy • " + path)
