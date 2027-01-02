# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QComboBox,QListWidget,QDoubleSpinBox,QSpinBox,QLineEdit,QFormLayout,QFileDialog)
from velvet_interface import components as c, assembly as a
from .solid_view import View


class LibraryDialog(QDialog):
    def __init__(self,owner,index=None):
        super().__init__(owner)
        self.owner,self.index = owner,index
        self.old = None if index is None else owner.parts[index]
        self.setWindowTitle("Eleanor • Component library")
        self.resize(980,540)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        title = QLabel("ELEANOR   /   Component library")
        title.setStyleSheet("font-size:18px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        def button(text,fn):
            b = QPushButton(text)
            b.clicked.connect(lambda:fn())
            top.addWidget(b)
            return b
        button("Open part",self.open_part)
        self.save = button("Save part",self.save_part)
        self.apply = button("Update" if self.old else "Insert",self.insert)
        self.apply.setObjectName("primary")
        button("Back",self.reject)
        body = QHBoxLayout()
        root.addLayout(body,1)
        self.listing = QListWidget()
        self.listing.addItems(list(c.CATALOG))
        self.listing.setFixedWidth(147)
        body.addWidget(self.listing)
        self.view = View()
        self.view.colour = (238,178,100)
        body.addWidget(self.view,1)
        side = QVBoxLayout()
        body.addLayout(side)
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.name.setFixedWidth(240)
        self.name.setStyleSheet("background:white;padding:8px")
        side.addWidget(self.name)
        self.form = QFormLayout()
        side.addLayout(self.form)
        self.material = QComboBox()
        self.material.addItems(["Custom density",*c.DENSITIES])
        side.addWidget(self.material)
        self.density = QDoubleSpinBox()
        self.density.setDecimals(3)
        self.density.setRange(.001,100)
        self.density.setSuffix(" g/cm³")
        side.addWidget(self.density)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setFixedWidth(240)
        self.info.setStyleSheet("background:#eee4d5;padding:9px")
        side.addWidget(self.info)
        side.addStretch()
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.listing.currentTextChanged.connect(lambda k:self.select(c.spec(k)))
        self.material.currentTextChanged.connect(self.preset)
        self.density.valueChanged.connect(self.update_density)
        self.select(c.current(self.old) if self.old else c.spec("Bearing"))

    def preset(self,title):
        if title in c.DENSITIES:
            self.density.setValue(c.DENSITIES[title])

    def update_density(self):
        if self.density.value()!=c.DENSITIES.get(self.material.currentText()):
            self.material.setCurrentIndex(0)
        self.refresh()

    def select(self,s):
        self.listing.blockSignals(True)
        self.listing.setCurrentRow(list(c.CATALOG).index(s["kind"]))
        self.listing.blockSignals(False)
        self.kind = s["kind"]
        name = self.kind
        i = 2
        while any(p["name"].casefold()==name.casefold() for p in self.owner.parts):
            name = self.kind+" "+str(i)
            i += 1
        self.name.setText(self.old["name"] if self.old else name)
        while self.form.rowCount():
            self.form.removeRow(0)
        self.fields = {}
        for key in c.CATALOG[self.kind]:
            if key in ("turns","teeth"):
                f = QSpinBox()
                f.setRange(*((1,12) if key=="turns" else (8,96)))
            else:
                f = QDoubleSpinBox()
                f.setDecimals(3)
                f.setRange(.1,500)
                f.setSuffix(" mm")
            f.setKeyboardTracking(False)
            f.setValue(s["values"][key])
            self.form.addRow({"mean":"Mean Ø","outside":"Outer Ø","head":"Head Ø"}.get(key,key.title()),f)
            self.fields[key] = f
            f.valueChanged.connect(self.refresh)
        self.density.setValue(s["density"])
        self.material.setCurrentText(next((k for k,v in c.DENSITIES.items() if v==s["density"]),"Custom density"))
        self.view.reset()
        self.refresh()

    def refresh(self):
        try:
            d = {k:f.value() for k,f in self.fields.items()}
            self.spec = c.spec(self.kind,d,self.density.value())
            m = c.mesh(self.spec)
            self.view.mesh = m
            extra = "\nPitch Ø %g mm"%(d["module"]*d["teeth"]) if "teeth" in d else ""
            self.info.setText("%.2f × %.2f × %.2f mm\n%.3f g estimated%s"%(*m.size,m.mass(self.density.value()),extra))
            self.status.setText(c.NOTES.get(self.kind,"Nominal geometry. Check material and tolerances."))
        except (ValueError,RuntimeError) as exc:
            self.view.mesh = None
            self.info.setText("Check dimensions")
            self.status.setText(str(exc))
        self.view.update()
        self.apply.setEnabled(self.view.mesh is not None)
        self.save.setEnabled(self.view.mesh is not None)

    def insert(self):
        p = c.part(self.spec,self.name.text().strip())
        if self.old:
            for key in ("position","yaw","mate","motion"):
                if key in self.old:
                    p[key] = self.old[key]
        elif self.owner.parts:
            p["position"][0] = float(max(part["position"][0]+m.size[0] for part,m in
                                         zip(self.owner.parts,self.owner.meshes))+5)
        proposed = self.owner.parts[:]
        i = len(proposed) if self.index is None else self.index
        proposed[i:i+1] = [p]
        try:
            parts,meshes = a.decode(a.encode(proposed))
            from velvet_interface.mechanics import clearance
            for j,row in enumerate(parts):
                if j==i or row.get("mate",[-1])[0]==i:
                    gap = clearance(parts,meshes,j)
                    a.require(gap is None or gap>=-1e-6,"Negative diametral clearance. Resize or detach the linked part.")
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.result_part = p
        self.accept()

    def save_part(self):
        path,_ = QFileDialog.getSaveFileName(self,"New part preset",self.kind+".part.json","JSON (*.json)")
        if path:
            try:
                with open(path,"xb") as f:
                    f.write(c.encode(self.spec))
                self.status.setText("Preset saved. Open it in any C70 assembly.")
            except (ValueError,OSError) as exc:
                self.status.setText(str(exc))

    def open_part(self):
        path,_ = QFileDialog.getOpenFileName(self,"Open a part preset","","JSON (*.json)")
        if path:
            try:
                with Path(path).open("rb") as f:
                    self.select(c.decode(f.read(4097)))
            except (ValueError,OSError) as exc:
                self.status.setText(str(exc))
