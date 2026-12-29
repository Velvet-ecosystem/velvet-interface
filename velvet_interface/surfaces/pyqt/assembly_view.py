# SPDX-License-Identifier: GPL-3.0-only
"""Owner-only assembly editor and mesh section inspector."""
from pathlib import Path
from contextlib import ExitStack
import json
import numpy as np

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QHBoxLayout, QInputDialog, QLabel, QListWidget, QMessageBox, QPushButton,
    QSlider, QVBoxLayout, QWidget,
)

from velvet_interface import assembly as a, drawing, mechanics
from . import mechanical_tools
from .drawing_board import Board, SKETCH
from .solid_view import View, SolidDialog


class Slice(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(300,200)

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor("#0d202f"))
        if not hasattr(self,"segments"):
            return
        p.setRenderHint(QPainter.Antialiasing)
        w,h = self.size_xy
        k = min((self.width()-36)/w,(self.height()-36)/h)
        left,top = (self.width()-k*w)/2,(self.height()-k*h)/2
        def screen(x,y):
            return QPointF(left+k*x,top+k*(h-y))
        p.setPen(QPen(QColor("#77e9d0"),1.8))
        for start,end in self.segments:
            p.drawLine(screen(*start),screen(*end))
        p.setPen(QPen(QColor("#ad9875"),1,Qt.DashLine))
        p.drawLine(screen(0,self.y),screen(w,self.y))
        p.setPen(QPen(QColor("#ffd07d"),5))
        for l,r in self.intervals:
            p.drawLine(screen(l,self.y),screen(r,self.y))


class Inspector(QDialog):
    def __init__(self,parent,mesh):
        super().__init__(parent)
        self.mesh = mesh
        self.resize(760,460)
        self.setWindowTitle("Local XY section • material along X")
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.slice = Slice()
        self.slice.size_xy = mesh.size[:2]
        row.addWidget(self.slice,1)
        self.listing = QListWidget()
        self.listing.setFixedWidth(225)
        row.addWidget(self.listing)
        self.controls = []
        for text in ("Section Z","Probe Y"):
            line = QHBoxLayout()
            layout.addLayout(line)
            label = QLabel()
            label.setFixedWidth(205)
            line.addWidget(label)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(1,999)
            slider.setValue(500)
            slider.valueChanged.connect(self.refresh)
            line.addWidget(slider)
            self.controls.append((label,slider,text))
        layout.addWidget(QLabel("Gold segments show material on this line. Values are directional, not minimum wall thickness."))
        close = QPushButton("Return to assembly")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        self.refresh()

    def refresh(self):
        values = []
        for (label,slider,text),extent in zip(self.controls,self.mesh.size[2:0:-1]):
            value = slider.value()*extent/1000
            values.append(value)
            label.setText("%s   %.3f mm"%(text,value))
        z,y = values
        self.slice.segments = a.section(self.mesh,z)
        self.slice.y = y
        self.listing.clear()
        try:
            intervals = a.spans(self.slice.segments,y)
            for i,(left,right) in enumerate(intervals,1):
                self.listing.addItem("%02d   %.3f mm\nX  %.3f → %.3f"%(i,right-left,left,right))
            if not intervals:
                self.listing.addItem("No material here")
        except ValueError as error:
            intervals = []
            self.listing.addItem(str(error))
        self.slice.intervals = intervals
        self.slice.update()


class AssemblyDialog(QDialog):
    def __init__(self,parent=None,raw=None):
        super().__init__(parent)
        self.parts,self.meshes = a.decode(raw) if raw is not None else ([],[])
        self.original = self.data()
        self.resize(980,560)
        self.setWindowTitle("Eleanor • Parametric assembly")
        self.setStyleSheet("""
          QWidget {background:#f8f4eb;color:#292638;font-size:14px}
          QPushButton,QComboBox,QDoubleSpinBox {background:white;border:1px solid #d7cbbb;
              padding:0 6px;min-height:34px;border-radius:5px}
          QPushButton#primary {background:#772846;color:white}
          QListWidget {background:white;border:1px solid #d7cbbb}
          QListWidget::item {padding:6px}
          QListWidget::item:selected {background:#772846;color:white}
        """)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        heading = QLabel("ELEANOR   /   Assembly")
        heading.setStyleSheet("font-size:18px;font-weight:bold;color:#772846")
        top.addWidget(heading,1)
        self.button(top,"Sketch",self.add)
        self.button(top,"Library",lambda:self.library()).setObjectName("primary")
        mechanical_tools.install(self,self.button(top,"Mechanics",lambda:None))
        self.button(top,"Fit",lambda:self.view.reset())
        self.button(top,"Save copy",self.save)
        if parent is not None:
            self.button(top,"Attach to project",self.accept).setObjectName("primary")
        self.button(top,"Back",self.reject)
        body = QHBoxLayout()
        root.addLayout(body,1)
        self.view = View()
        self.view.tilt = 65
        body.addWidget(self.view,1)
        panel = QWidget()
        panel.setFixedWidth(268)
        body.addWidget(panel)
        side = QVBoxLayout(panel)
        side.setContentsMargins(0,0,0,0)
        self.listing = QListWidget()
        self.listing.currentRowChanged.connect(self.refresh)
        side.addWidget(self.listing,1)
        controls = QGridLayout()
        side.addLayout(controls)
        for i,(title,fn) in enumerate((("Edit part",self.edit),("3D settings",self.settings),
                                      ("Place / name",self.place),("Section",self.inspect),
                                      ("Export STL",self.export),("Remove",self.remove))):
            controls.addWidget(self.make_button(title,fn),i//2,i%2)
        self.report = QLabel()
        self.report.setWordWrap(True)
        self.report.setTextFormat(Qt.PlainText)
        self.report.setStyleSheet("background:#efe6d8;padding:6px")
        side.addWidget(self.report)
        bottom = QHBoxLayout()
        root.addLayout(bottom)
        self.mode = QComboBox()
        self.mode.addItems(["Assembled","Exploded","Selected only"])
        self.mode.currentIndexChanged.connect(self.refresh)
        bottom.addWidget(self.mode)
        self.gap = QDoubleSpinBox()
        self.gap.setPrefix("Gap  ")
        self.gap.setSuffix(" mm")
        self.gap.setRange(.1,500)
        self.gap.setValue(18)
        self.gap.valueChanged.connect(self.refresh)
        bottom.addWidget(self.gap)
        self.total = QLabel()
        bottom.addWidget(self.total,1)
        self.populate(0)

    def make_button(self,title,fn):
        button = QPushButton(title)
        button.clicked.connect(lambda:self.run(fn))
        return button

    def button(self,row,title,fn):
        button = self.make_button(title,fn)
        row.addWidget(button)
        return button

    def run(self,fn):
        try:
            fn()
        except (ValueError,RuntimeError,OSError,ImportError) as error:
            QMessageBox.warning(self,"Assembly unchanged",str(error))

    def data(self):
        return a.encode(self.parts)

    def populate(self,index):
        self.listing.blockSignals(True)
        self.listing.clear()
        for i,p in enumerate(self.parts,1):
            self.listing.addItem("%02d   %s"%(i,p["name"]))
        self.listing.setCurrentRow(min(index,len(self.parts)-1))
        self.listing.blockSignals(False)
        self.refresh()

    def refresh(self,*_):
        i = self.listing.currentRow()
        self.gap.setEnabled(self.mode.currentIndex()==1)
        if i<0:
            self.report.setText("Choose Library or Sketch to start.")
            self.total.setText("Up to 12 components")
            self.view.mesh = None
        else:
            p,m = self.parts[i],self.meshes[i]
            scene = a.compose(self.parts,self.meshes,self.gap.value() if self.mode.currentIndex()==1 else 0)
            scene.palette = np.repeat([[231,156,94] if j==i else [196,216,228]
                                         for j in range(len(self.parts))],
                                        [len(t.triangles) for t in self.meshes],axis=0)
            self.view.mesh = m if self.mode.currentIndex()==2 else scene
            self.total.setText("%d parts   •   %.2f g total"%(len(self.parts),scene.grams))
            self.report.setText(("%s   •   %.2f g\n%.2f × %.2f × %.2f mm\nXYZ   %g, %g, %g") %
                                (p["mode"].capitalize(),m.mass(p["density"]),*m.size,*p["position"]))
            gap = mechanics.clearance(self.parts,self.meshes,i)
            if gap is not None:
                self.report.setText(self.report.text()+"\nØ gap %.4g mm • bore %d"%(gap,p["mate"][1]+1))
        self.view.update()

    def index(self):
        i = self.listing.currentRow()
        a.require(i>=0,"Select a component first.")
        return i

    def replace(self,i,part):
        # Build all candidate geometry before replacing any live state.
        proposed = self.parts[:]
        proposed[i:i+1] = [part]
        self.parts,self.meshes = a.decode(a.encode(proposed))
        self.populate(i)

    def add(self):
        with ExitStack() as stack:
            self._add(stack)

    def _add(self,stack):
        a.require(len(self.parts)<a.LIMIT,"Maximum 12 components.")
        choices = ["Open sketch JSON","Draw new sketch"]
        if SKETCH in getattr(self.parent(),"files",{}):
            choices.insert(0,"Copy project sketch")
        if self.parts:
            choices.append("Copy selected part")
        choice,ok = QInputDialog.getItem(self,"New component","Source",choices,0,False)
        if not ok:
            return
        name,ok = QInputDialog.getText(self,"New component","Name")
        if not ok:
            return
        if choice=="Copy selected part":
            part = dict(self.parts[self.index()],name=name)
        else:
            raw = None
            if choice=="Copy project sketch":
                raw = self.parent().files[SKETCH]
            elif choice=="Open sketch JSON":
                path,_ = QFileDialog.getOpenFileName(self,"Open sketch","","Sketch (*.json)")
                if not path:
                    return
                with Path(path).open("rb") as stream:
                    raw = stream.read(65537)
            board = Board(self,raw)
            stack.callback(board.deleteLater)
            if raw is None and not board.exec_():
                return
            op = SolidDialog(board,{})
            if not op.exec_():
                return
            part = a.recipe(name,board.items,**op.operation())
        part.pop("mate",None)
        part.pop("motion",None)
        part["position"] = [0,0,max((p["position"][2]+m.size[2] for p,m in
                                    zip(self.parts,self.meshes)),default=0)]
        self.replace(len(self.parts),part)

    def library(self,index=None):
        from .component_view import LibraryDialog
        dialog = LibraryDialog(self,index)
        try:
            if dialog.exec_():
                self.replace(len(self.parts) if index is None else index,dialog.result_part)
        finally:
            dialog.deleteLater()

    def edit(self):
        i = self.index()
        part = self.parts[i]
        if part["mode"] in ("component","fastener"):
            return self.library(i)
        original = a.sketch(part)
        editor = Board(self,drawing.dump(original))
        try:
            self._edit(i,part,original,editor)
        finally:
            editor.deleteLater()

    def _edit(self,i,part,original,editor):
        if not editor.exec_():
            return
        rows = editor.items
        updated = dict(part,sketch=json.loads(drawing.dump(rows)))
        if [r[0] for r in original]!=[r[0] for r in rows]:
            setup = SolidDialog(editor,{})
            if not setup.exec_():
                return
            updated.update(setup.operation())
        elif part["mode"]=="extrude":
            n = part["profile"]
            if original[n][0]=="Band":
                if part["parameter"]==original[n][9]:
                    updated["parameter"] = rows[n][9]
                if part["density"]==original[n][10]:
                    updated["density"] = rows[n][10]
        self.replace(i,updated)

    def settings(self):
        i = self.index()
        part = self.parts[i]
        if part["mode"] in ("component","fastener"):
            return self.library(i)
        board = Board(self,drawing.dump(a.sketch(part)))
        try:
            setup = SolidDialog(board,part)
            if setup.exec_():
                self.replace(i,dict(part,**setup.operation()))
        finally:
            board.deleteLater()

    def place(self):
        i = self.index()
        part = self.parts[i]
        dialog = QDialog(self)
        dialog.setWindowTitle("Placement before Z rotation • mm")
        form = QFormLayout(dialog)
        from PyQt5.QtWidgets import QLineEdit
        name = QLineEdit(part["name"])
        form.addRow("Name",name)
        fields = []
        for axis,value in zip("XYZ",part["position"]):
            field = QDoubleSpinBox()
            field.setDecimals(3)
            field.setRange(-5000,5000)
            field.setValue(value)
            field.setEnabled("mate" not in part)
            fields.append(field)
            form.addRow(axis,field)
        yaw = QDoubleSpinBox()
        yaw.setRange(-360,360)
        yaw.setDecimals(3)
        yaw.setValue(part.get("yaw",0))
        form.addRow("Z angle °",yaw)
        if "mate" in part:
            form.addRow(QLabel("Detach alignment to change XYZ."))
        apply = QPushButton("Apply")
        apply.clicked.connect(dialog.accept)
        form.addRow(apply)
        if dialog.exec_():
            self.replace(i,dict(part,name=name.text().strip(),yaw=yaw.value(),position=[f.value() for f in fields]))
        dialog.deleteLater()

    def inspect(self):
        inspector = Inspector(self,self.meshes[self.index()])
        inspector.exec_()
        inspector.deleteLater()

    def remove(self):
        from velvet_interface.motion import saved
        i = self.index()
        cfg = saved(self.parts)
        from velvet_interface.timing import banks, ROLES
        a.require(cfg is None or i>max(b[k] for b in banks(cfg) for k in ROLES),
                  "Clear the motion setup before removing or renumbering driven components.")
        if QMessageBox.question(self,"Remove part","Remove this component?",
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            a.require(all(p.get("mate",[-1])[0]!=i for p in self.parts),"Detach dependent components first.")
            for part in self.parts:
                if part.get("mate",[-1])[0]>i:
                    part["mate"][0] -= 1
            del self.parts[i]
            del self.meshes[i]
            self.populate(i)

    def export(self):
        i = self.index()
        path,_ = QFileDialog.getSaveFileName(self,"Export selected part only","Part.stl","STL (*.stl)")
        if path:
            with Path(path).open("xb") as stream:
                stream.write(self.meshes[i].stl())

    def save(self):
        path,_ = QFileDialog.getSaveFileName(self,"New private assembly",a.FILE,"JSON (*.json)")
        if path:
            with Path(path).open("xb") as stream:
                stream.write(self.data())
            if self.parent() is None:
                self.original = self.data()

    def reject(self):
        if self.data()==self.original or QMessageBox.question(
                self,"Unsaved edits","Discard assembly edits?",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            super().reject()
