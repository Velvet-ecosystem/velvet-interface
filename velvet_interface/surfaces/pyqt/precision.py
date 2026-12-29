# SPDX-License-Identifier: GPL-3.0-only
"""Numeric feature controls for the private drawing board."""
import math
from PyQt5.QtWidgets import (QDialog, QFormLayout, QComboBox, QDoubleSpinBox,
                             QSpinBox, QLabel, QPushButton, QMenu)
from velvet_interface import drawing as model


class Parameters(QDialog):
    def __init__(self, parent, kind, values):
        super().__init__(parent)
        self.setWindowTitle(kind)
        self.setMinimumWidth(360)
        self.kind = kind
        self.form = QFormLayout(self)
        self.form.setVerticalSpacing(4)
        self.fields = []
        if kind == "Band":
            self.material = QComboBox()
            self.material.addItems(model.DENSITIES)
            self.material.setCurrentText(next((k for k,v in model.DENSITIES.items()
                                                if v == values[-1]),"Custom"))
            self.form.addRow("Material", self.material)
        names = {
            "Band": ["Centre X","Centre Y","Bore Ø mm","Wall mm","Band width mm","Density g/cm³"],
            "Bolt circle": ["Centre X","Centre Y","Pitch circle Ø mm","Hole Ø mm","Holes","Start angle °"],
            "Concentric": ["Diameter mm"], "Tangent":["Diameter mm","Bearing °"],
            "Rotate":["Pivot X","Pivot Y","Rotation °"],
            "Mirror X":["Horizontal axis Y"], "Mirror Y":["Vertical axis X"],
        }
        for title,value in zip(names[kind],values):
            if title == "Holes":
                field = QSpinBox()
                field.setRange(2,64)
            else:
                field = QDoubleSpinBox()
                field.setDecimals(3)
                field.setRange(-360 if "°" in title else 0,360 if "°" in title else 2000)
            field.setValue(value)
            self.fields.append(field)
            self.form.addRow(title,field)
        if kind == "Band":
            self.circumference = QDoubleSpinBox()
            self.circumference.setDecimals(3)
            self.circumference.setRange(0, 2000*math.pi)
            self.circumference.setValue(self.fields[2].value()*math.pi)
            self.form.addRow("Inside length mm",self.circumference)
            self.fields[2].valueChanged.connect(self.sync_length)
            self.circumference.valueChanged.connect(self.sync_diameter)
            self.result_label = QLabel()
            self.material.currentTextChanged.connect(self.set_density)
            self.fields[-1].setEnabled(self.material.currentText()=="Custom")
            for field in self.fields:
                field.valueChanged.connect(self.estimate)
            self.form.addRow(self.result_label)
            self.estimate()
        apply = QPushButton("Apply")
        apply.setObjectName("primary")
        apply.clicked.connect(self.accept)
        self.form.addRow(apply)

    def sync_length(self, diameter):
        self.circumference.blockSignals(True)
        self.circumference.setValue(diameter*math.pi)
        self.circumference.blockSignals(False)

    def sync_diameter(self, length):
        self.fields[2].blockSignals(True)
        self.fields[2].setValue(length/math.pi)
        self.fields[2].blockSignals(False)
        self.estimate()

    def set_density(self, name):
        self.fields[-1].setEnabled(name=="Custom")
        if name != "Custom":
            self.fields[-1].setValue(model.DENSITIES[name])

    def estimate(self):
        try:
            c,v,g = model.band(*self.values()[2:])
            self.result_label.setText("Inside circumference %.2f mm\nPlain band  •  %.1f mm³  •  ≈ %.2f g" % (c,v,g))
        except ValueError:
            self.result_label.setText("Enter positive measurements.")

    def values(self):
        return [field.value() for field in self.fields]


def edit(board, kind=None):
    items = board.items
    selected = board.pick.currentIndex()-1
    w,h = model.bounds(items)
    mid = w/2,h/2
    editing = kind is None
    if editing:
        if selected < 0 or items[selected][0] not in model.SPECIAL:
            raise ValueError("Select a band, bolt circle or linked circle first.")
        kind = items[selected][0]
    if kind in ("Rotate","Mirror X","Mirror Y"):
        if selected < 0:
            raise ValueError("Select an object first.")
        a,b = model.anchor(items[selected])
        values = {"Rotate":[a,b,90],"Mirror X":[h/2],"Mirror Y":[w/2]}[kind]
        dlg = Parameters(board,kind,values)
        if dlg.exec_():
            args = dlg.values()
            if kind == "Mirror X":
                args = [0,args[0]]
            elif kind == "Mirror Y":
                args = [args[0],0]
            board.commit(model.transform(items,selected,kind,*args))
        return
    if kind in model.LINKS:
        parent = items[selected][5] if editing else selected
        if parent < 0 or items[parent][0] not in ("Circle",*model.LINKS):
            raise ValueError("First select a circle to act as parent.")
        args = list(items[selected][6:]) if editing else [6,0]
    elif editing:
        args = list(items[selected][5:])
    elif kind == "Band":
        args = [*mid,20,2,6,10.36]
    else:
        args = [*mid, min(w,h)*.6, min(w,h)*.06, 6, 0]
    dlg = Parameters(board,kind,args)
    if not dlg.exec_():
        return
    args = dlg.values()
    if kind in model.LINKS:
        args = [parent,args[0],args[1] if len(args)>1 else 0]
    row = model.feature(kind,args,items[:selected] if editing else items,(w,h))
    out = list(items)
    if editing:
        out[selected] = row
    else:
        out.append(row)
    board.commit(out)
    board.pick.setCurrentIndex(selected+1 if editing else len(out))


def install(board, button):
    menu = QMenu(board)
    menu.setStyleSheet("QMenu::item{padding:8px 20px} QMenu::item:selected{background:#772846;color:white}")
    button.setMenu(menu)
    for title, kind in (("Ring size && weight","Band"),("Bolt circle","Bolt circle"),
                        ("Concentric circle","Concentric"),("External tangent","Tangent"),
                        ("Edit feature",None),("Rotate","Rotate"),
                        ("Mirror across horizontal","Mirror X"),("Mirror across vertical","Mirror Y")):
        menu.addAction(title).triggered.connect(lambda checked=False,k=kind: run(board,k))
    layers = menu.addMenu("Visible layers")
    for layer in ("PROFILE","DIMENSIONS","CENTRE","GUIDES"):
        action = layers.addAction(layer.title())
        action.setCheckable(True)
        action.setChecked(True)
        action.toggled.connect(lambda on,k=layer: board.paper.visibility(k,on))
    menu.addAction("Fit sheet").triggered.connect(lambda: board.paper.fit())


def run(board,kind=None):
    try:
        edit(board,kind)
    except ValueError as exc:
        board.note.setText(str(exc))
