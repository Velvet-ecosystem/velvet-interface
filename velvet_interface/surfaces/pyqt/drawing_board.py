# SPDX-License-Identifier: GPL-3.0-only
"""Private, offline two-point drawing editor."""
from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QInputDialog, QDialog, QDoubleSpinBox, QFileDialog, QGridLayout,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from velvet_interface import drawing as model
from . import precision

SKETCH = "Eleanor.sketch.json"


class Paper(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.zoom = 1.
        self.offset = QPointF()
        self.hidden = set()
        self.drag = None
        self.setMinimumSize(320, 210)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def visibility(self,layer,visible):
        if visible:
            self.hidden.discard(layer)
        else:
            self.hidden.add(layer)
        self.update()

    def fit(self):
        self.zoom = 1.
        self.offset = QPointF()
        self.update()

    def magnify(self,factor,point=None):
        old = self.zoom
        self.zoom = min(32.,max(1.,old*factor))
        if self.zoom == 1:
            self.fit()
            return
        pivot = QPointF(point)-QPointF(self.width()/2,self.height()/2) if point is not None else QPointF()
        self.offset = pivot + (self.offset-pivot)*(self.zoom/old)
        self.update()

    def wheelEvent(self,event):
        self.magnify(1.25 if event.angleDelta().y()>0 else .8,event.pos())

    def mouseReleaseEvent(self,event):
        self.drag = None

    def transform(self):
        w,h = model.bounds(self.editor.items)
        k = min((self.width()-24)/w, (self.height()-24)/h)
        k *= self.zoom
        return k, (self.width()-w*k)/2+self.offset.x(), (self.height()-h*k)/2+self.offset.y()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c2130"))
        k, left, top = self.transform()
        p.translate(left, top)
        p.scale(k, k)
        p.setRenderHint(QPainter.Antialiasing)
        w,h = model.bounds(self.editor.items)
        step = next(n for n in (1,2,5,10,20,50,100,200) if n*k >= 12)
        for i in range(0, max(w,h)+1,step):
            p.setPen(QPen(QColor("#385569" if i % (step*2) == 0 else "#223d50"), 0))
            if i <= w:
                p.drawLine(QPointF(i,0), QPointF(i,h))
            if i <= h:
                p.drawLine(QPointF(0,i), QPointF(w,i))
        p.setPen(QPen(QColor("#64839a"),0))
        p.drawRect(QRectF(0,0,w,h))
        font = QFont("Monospace")
        font.setPixelSize(max(3,round(11/k)))
        p.setFont(font)
        e = self.editor
        for index, item in enumerate(e.items):
            for tag, layer, data in model.primitives(item, (w,h), e.items):
                if layer in self.hidden:
                    continue
                colour = "#67f3d0" if index == e.pick.currentIndex()-1 else "#eff7ff"
                if layer == "DIMENSIONS":
                    colour = "#ffca7a"
                pen = QPen(QColor(colour), max(.27, 1.3/k))
                if layer in ("CENTRE","GUIDES"):
                    pen.setColor(QColor("#76aec9"))
                    pen.setStyle(Qt.DashDotLine if layer == "CENTRE" else Qt.DashLine)
                p.setPen(pen)
                x,y = data[:2]
                if tag == "line":
                    p.drawLine(QPointF(x,h-y), QPointF(data[2],h-data[3]))
                elif tag == "arc":
                    r,a,sweep = data[2:]
                    p.drawArc(QRectF(x-r,h-y-r,2*r,2*r),round(a*16),round(sweep*16))
                elif tag == "circle":
                    p.drawEllipse(QPointF(x,h-y), data[2], data[2])
                else:
                    offset = max(0, font.pixelSize()-3)*len(data[2])*.3
                    p.drawText(QPointF(max(0,x-offset),h-y), data[2])
        if e.start:
            p.setPen(QPen(QColor("#f9ce7b"), .45))
            p.drawEllipse(QPointF(e.start[0],h-e.start[1]), 1.2, 1.2)

    def point(self, event):
        k, left, top = self.transform()
        x,y = (event.x()-left)/k, self.editor.items.height-(event.y()-top)/k
        digits = 0 if self.editor.snap.isChecked() else 3
        return round(x,digits), round(y,digits)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.offset += QPointF(event.pos()-self.drag)
            self.drag = event.pos()
            self.update()
            return
        x,y = self.point(event)
        self.editor.position.setText("X %g   Y %g mm" % (x,y))

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton or self.editor.mode.currentText()=="Pan":
            self.drag = event.pos()
            return
        if event.button() == Qt.LeftButton:
            x,y = self.point(event)
            if 0 <= x <= self.editor.items.width and 0 <= y <= self.editor.items.height:
                self.editor.tap(x,y)


class Board(QDialog):
    def __init__(self, parent=None, raw=None):
        super().__init__(parent)
        self.setWindowTitle("Eleanor • Drawing board")
        self.resize(1040, 640)
        self.items = model.load(raw) if raw is not None else model.Sheet()
        self.original = (model.bounds(self.items), self.items[:])
        self.history, self.future = [], []
        self.start = None
        self.setStyleSheet("""
            QWidget {background:#f7f4ed;color:#262335;font-size:14px}
            QPushButton,QComboBox,QDoubleSpinBox {min-height:34px;padding:0 6px;
                background:#fff;border:1px solid #d5c9bc;border-radius:5px}
            QPushButton#primary {background:#772846;color:#fff}
            QPushButton:disabled {color:#a49a98}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(7,5,7,5)
        root.setSpacing(4)
        top = QHBoxLayout()
        root.addLayout(top)
        title = QLabel("ELEANOR   /   Drawing board")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title, 1)
        self.undo = self.button(top, "Undo", lambda: self.travel(self.history,self.future))
        self.redo = self.button(top, "Redo", lambda: self.travel(self.future,self.history))
        self.button(top, "3D", self.solid).setObjectName("primary")
        self.button(top, "SVG", lambda: self.export("svg"))
        self.button(top, "DXF", lambda: self.export("dxf"))
        self.button(top, "Back", self.reject)
        strip = QHBoxLayout()
        root.addLayout(strip)
        self.mode = QComboBox()
        self.mode.addItems(["Draw / edit","Select","Move","Pan"])
        strip.addWidget(self.mode)
        self.sheet_button = self.button(strip, "Sheet", self.sheet_dialog)
        self.button(strip, "Templates", self.templates)
        self.button(strip, "Link spacing", self.link_dialog)
        tools = QPushButton("Precision")
        strip.addWidget(tools)
        precision.install(self,tools)
        self.button(strip,"−",lambda:self.paper.magnify(.8))
        self.button(strip,"+",lambda:self.paper.magnify(1.25))
        strip.addStretch(1)
        self.position = QLabel()
        self.position.setMaximumWidth(132)
        strip.addWidget(self.position)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        self.paper = Paper(self)
        body.addWidget(self.paper, 1)
        side = QVBoxLayout()
        side.setSpacing(3)
        body.addLayout(side)
        self.pick = QComboBox()
        self.pick.setFixedWidth(218)
        self.tool = QComboBox()
        self.tool.addItems(model.TOOLS[:-1])
        side.addWidget(self.pick)
        side.addWidget(self.tool)
        self.hint = QLabel()
        self.hint.setFixedWidth(218)
        self.hint.setWordWrap(True)
        side.addWidget(self.hint)
        grid = QGridLayout()
        grid.setVerticalSpacing(2)
        side.addLayout(grid)
        self.labels = []
        self.values = []
        for i, name in enumerate(("X1","Y1","X2","Y2")):
            spin = QDoubleSpinBox()
            spin.setDecimals(3)
            spin.setRange(0, 2000)
            spin.setValue((20,20,60,40)[i])
            self.labels.append(QLabel(name))
            grid.addWidget(self.labels[-1], (i//2)*2, i%2)
            grid.addWidget(spin, (i//2)*2+1, i%2)
            self.values.append(spin)
        self.extra = QDoubleSpinBox()
        self.extra.setDecimals(3)
        self.extra.setRange(.001, 1000)
        self.extra.setValue(5)
        side.addWidget(self.extra)
        self.snap = QCheckBox("Snap taps to 1 mm")
        self.snap.setChecked(True)
        side.addWidget(self.snap)
        row = QHBoxLayout()
        side.addLayout(row)
        self.apply_button = self.button(row, "Add", self.apply)
        self.remove = self.button(row, "Delete", self.delete)
        side.addStretch(1)
        self.mode.currentIndexChanged.connect(self.reset)
        self.note = QLabel()
        self.note.setWordWrap(True)
        footer = QHBoxLayout()
        root.addLayout(footer)
        footer.addWidget(self.note, 1)
        if parent is not None:
            self.button(footer, "Attach to project", self.attach).setObjectName("primary")
        else:
            self.button(footer, "Save sketch", lambda: self.export("json")).setObjectName("primary")
        self.pick.currentIndexChanged.connect(self.select)
        self.tool.currentIndexChanged.connect(self.change_tool)
        self.render()

    def button(self, layout, text, slot):
        button = QPushButton(text)
        layout.addWidget(button)
        button.clicked.connect(lambda: slot())
        return button

    def change_tool(self, *_):
        self.extra.setValue(90 if self.tool.currentText() == "Arc" else 5)
        self.reset()

    def reset(self, *_):
        self.start = None
        self.paper.update()
        kind = self.tool.currentText()
        self.extra.setVisible(kind in ("Arc","Rounded"))
        self.extra.setPrefix("Sweep ° " if kind == "Arc" else "Radius mm ")
        self.hint.setText({
            "Arc":"Centre → start, counterclockwise",
            "Rounded":"Opposite corners + radius",
            "Circle":"Centre → rim",
            "Square":"Corner → opposite. X sets size.",
            "Rectangle":"Opposite corners",
            "Horizontal":"Y2 follows Y1",
            "Vertical":"X2 follows X1",
            "Measure":"Two points • distance only",
        }.get(self.tool.currentText(), "Start → end"))
        self.note.setText(["Two taps, or enter millimetres and use Add or Update.",
                           "Tap an edge to select it. Edit its coordinates or delete it.",
                           "Tap an edge, then tap where that point should move.", "Drag to pan. Precision → Fit sheet resets the view."][self.mode.currentIndex()])

    def select(self, i):
        linked = i > 0 and self.items[i-1][0] == "Spacing"
        special = i > 0 and self.items[i-1][0] in model.SPECIAL
        self.tool.setVisible(not special)
        for field in self.values + self.labels:
            field.setVisible(not special)
        self.tool.setEnabled(not linked)
        self.apply_button.setEnabled(not linked)
        for field in self.values:
            field.setEnabled(not linked)
        if i > 0:
            item = self.items[i-1]
            self.tool.setCurrentText(item[0])
            if item[0] in ("Rounded","Arc"):
                self.extra.setValue(item[5])
            for field, n in zip(self.values, item[1:]):
                field.setValue(n)
        self.apply_button.setText("Update" if i > 0 else "Add")
        self.remove.setEnabled(i > 0)
        self.reset()
        if special:
            self.extra.hide()
            self.apply_button.setText("Edit feature")
            self.hint.setText(item[0]+" • "+model.size(item)+" mm")
            if item[0] == "Band":
                c,vol,mass = model.band(*item[7:])
                self.hint.setText("Plain band • bore Ø%g mm\nInside %.2f mm\nWidth %g mm • Wall %g mm\nDensity %g g/cm³\nEstimated %.2f g" %
                                  (item[7],c,item[9],item[8],item[10],mass))
        if linked:
            self.hint.setText("Linked elements %d and %d" % (item[5]+1,item[6]+1))
            self.extra.hide()

    def render(self):
        self.sheet_button.setText("%d × %d mm" % model.bounds(self.items))
        self.pick.blockSignals(True)
        self.pick.clear()
        self.pick.addItem("+ New element")
        for i, item in enumerate(self.items, 1):
            self.pick.addItem("%d · %s · %s" % (i,item[0],model.size(item)))
        self.pick.blockSignals(False)
        self.select(0)
        self.undo.setEnabled(bool(self.history))
        self.redo.setEnabled(bool(self.future))

    def resize_sheet(self, width, height):
        self.commit(model.rebuild(self.items,(width,height)))

    def sheet_dialog(self):
        w,h = model.bounds(self.items)
        width, ok = QInputDialog.getInt(self,"Sheet","Width in mm",w,20,2000)
        if ok:
            height, ok = QInputDialog.getInt(self,"Sheet","Height in mm",h,20,2000)
            if ok:
                try:
                    self.resize_sheet(width,height)
                except ValueError as exc:
                    self.note.setText(str(exc))

    def templates(self):
        name, ok = QInputDialog.getItem(self, "Start a new sheet", "Replace sheet (undo available)",
                                         ["Mechanical","Jewellery"],0,False)
        if ok:
            self.commit(model.template(name))

    def link_dialog(self):
        indices = [i for i,t in enumerate(self.items) if t[0] not in ("Spacing","Measure")]
        if len(indices) < 2:
            self.note.setText("Draw two objects to link their centres.")
            return
        options = [self.pick.itemText(i+1) for i in indices]
        chosen = []
        for label in ("First centre","Second centre"):
            text,ok = QInputDialog.getItem(self,"Linked spacing",label,options,0,False)
            if not ok:
                return
            n = options.index(text)
            chosen.append(indices.pop(n))
            options.pop(n)
        try:
            self.commit(self.items + [("Spacing",0,0,0,0,*chosen)])
        except ValueError as exc:
            self.note.setText(str(exc))

    def tap(self, x, y):
        mode = self.mode.currentIndex()
        if mode:
            if self.start is None:
                index = model.hit(self.items,x,y,max(.05,8/self.paper.transform()[0]), self.paper.hidden)
                if index is None:
                    self.note.setText("Tap closer to an edge.")
                    return
                self.pick.setCurrentIndex(index+1)
                if mode == 2:
                    self.start = x,y
                    self.note.setText("Tap the destination.")
                    self.paper.update()
            else:
                a,b = self.start
                self.start = None
                try:
                    self.commit(model.move(self.items,self.pick.currentIndex()-1,x-a,y-b))
                except ValueError as exc:
                    self.note.setText(str(exc))
                self.paper.update()
            return
        if not self.tool.isVisibleTo(self):
            self.note.setText("Choose Edit feature to change parameters.")
            return
        if not self.apply_button.isEnabled():
            self.note.setText("Select New element or move the linked objects.")
            return
        if self.start is None:
            self.start = (x,y)
            self.note.setText("First point set. Tap the second point to commit.")
            self.paper.update()
        else:
            for field, n in zip(self.values, (*self.start,x,y)):
                field.setValue(n)
            self.apply()

    def commit(self, items):
        dims = model.bounds(items) if isinstance(items,model.Sheet) else model.bounds(self.items)
        items = model.rebuild(items,dims)
        self.history = (self.history + [self.items])[-100:]
        self.future.clear()
        if model.bounds(items) != model.bounds(self.items):
            self.paper.fit()
        self.items = items
        self.render()

    def apply(self):
        if not self.tool.isVisibleTo(self):
            precision.run(self)
            return
        self.start = None
        self.paper.update()
        try:
            kind = self.tool.currentText()
            extra = [self.extra.value()] if kind in ("Arc","Rounded") else []
            item = model.shape(kind, *(s.value() for s in self.values), *extra,
                               sheet=model.bounds(self.items))
            i = self.pick.currentIndex()
            if not i and len(self.items) >= model.LIMIT:
                raise ValueError("100 elements per sketch.")
            self.commit(self.items[:i-1]+[item]+self.items[i:] if i else self.items+[item])
            self.note.setText(item[0] + " • " + model.size(item) + " mm")
        except ValueError as error:
            self.note.setText(str(error))

    def delete(self):
        i = self.pick.currentIndex()
        if i > 0:
            try:
                self.commit(model.remove(self.items,i-1))
            except ValueError as exc:
                self.note.setText(str(exc))

    def travel(self, source, target):
        if source:
            target.append(self.items)
            if model.bounds(source[-1]) != model.bounds(self.items):
                self.paper.fit()
            self.items = source.pop()
            self.render()

    def attach(self):
        if not self.items:
            self.note.setText("Add an element first. Remove an existing sketch in Projects.")
            return
        self.accept()

    def reject(self):
        if (model.bounds(self.items), self.items) == self.original or QMessageBox.question(
                self, "Unsaved sketch", "Discard changes to this sketch?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            super().reject()

    def solid(self):
        try:
            from .solid_view import SolidDialog
        except ImportError:
            self.note.setText("Install NumPy and SciPy for the 3D tools.")
            return
        SolidDialog(self).exec_()

    def export(self, extension):
        if not self.items:
            self.note.setText("Add an element before exporting.")
            return
        name, _ = QFileDialog.getSaveFileName(self, "Export private drawing",
                                               "Drawing." + extension, "*." + extension)
        if name:
            try:
                data = {"json":model.dump, "svg":model.svg, "dxf":model.dxf}[extension](self.items)
                with Path(name).open("xb") as file:
                    file.write(data)
                if extension == "json":
                    self.original = (model.bounds(self.items), self.items[:])
                self.note.setText("Saved " + extension.upper() + " copy.")
            except OSError:
                self.note.setText("Cannot save. Choose a new writable filename.")
