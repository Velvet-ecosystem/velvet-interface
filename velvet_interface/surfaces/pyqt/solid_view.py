# SPDX-License-Identifier: GPL-3.0-only
"""Lightweight orthographic inspection with a CPU depth buffer."""
from pathlib import Path
import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPainter, QColor
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)
from velvet_interface import drawing, solids


def raster(mesh, w, h, yaw, tilt, zoom, colour):
    a,b = np.radians([yaw,tilt])
    c,s = np.cos(a), np.sin(a)
    t,u = np.cos(b), np.sin(b)
    matrix = np.array([[c,-s,0],[-s*t,-c*t,u],[s*u,c*u,t]])
    vertices = (mesh.triangles-mesh.size/2)@matrix.T
    normals = mesh.normals@matrix.T
    scale = .83*min(w/max(1e-9,np.ptp(vertices[:,:,0])),
                    h/max(1e-9,np.ptp(vertices[:,:,1]))) * zoom
    visible = normals[:,2]>1e-8
    pts = vertices[visible]
    ns = normals[visible]
    pts[:,:,0] = w/2 + scale*pts[:,:,0]
    pts[:,:,1] = h/2 - scale*pts[:,:,1]
    light = np.maximum(0,ns@np.array([-.35,.68,.64]))
    shine = np.maximum(0, ns@np.array([-.2,.38,.903]))**24
    if hasattr(mesh,"palette"):
        colour = mesh.palette[visible]
    colors = np.clip((.28+.69*light[:,None])*np.array(colour)+68*shine[:,None],0,255)
    pixels = np.full((h*w,3),[13,32,47],np.uint8)
    depth = np.full(h*w,-np.inf)
    # Intersect each visible triangle with horizontal scan lines, then
    # interpolate depth along the covered span, including hidden surfaces.
    def expand(lo,hi):
        counts = np.maximum(0,hi-lo)
        idx = np.repeat(np.arange(len(lo)),counts)
        return idx, lo[idx]+np.arange(len(idx))-(np.cumsum(counts)-counts)[idx]
    def ceil_clip(x,limit):
        return np.ceil(x).clip(0,limit).astype(int)
    for block in range(0,len(pts),128):
        faces = pts[block:block+128]
        ys = faces[:,:,1]
        ids,y = expand(ceil_clip(ys.min(1),h),ceil_clip(ys.max(1),h))
        if not len(y):
            continue
        face = faces[ids]
        edge = np.roll(face,-1,axis=1)-face
        dy = edge[:,:,1]
        frac = (y[:,None]-face[:,:,1])/np.where(dy==0,1,dy)
        valid = np.where(dy>0,(frac>=0)&(frac<1),(dy<0)&(frac>0)&(frac<=1))
        x = face[:,:,0]+frac*edge[:,:,0]
        left = np.where(valid,x,np.inf).min(1)
        right = np.where(valid,x,-np.inf).max(1)
        lines,xx = expand(ceil_clip(left,w),ceil_clip(right,w))
        if not len(xx):
            continue
        yy = y[lines]
        tri = ids[lines]
        p0 = faces[tri,0]
        nx,ny,nz = ns[tri+block].T
        z = p0[:,2] + ((p0[:,0]-xx)*nx+(yy-p0[:,1])*ny)/(scale*nz)
        at = yy*w+xx
        np.maximum.at(depth,at,z)
        chosen = depth[at]==z
        pixels[at[chosen]] = colors[tri[chosen]+block]
    return pixels.reshape(h,w,3)


class View(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(260,240)
        self.mesh = self.drag = None
        self.colour = (208,221,231)
        self.reset()

    def reset(self):
        self.yaw,self.tilt,self.zoom = -32,52,1
        self.update()

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0d202f"))
        if self.mesh is None:
            return
        factor = min(1,(360 if self.drag is not None else 820)/max(self.width(),self.height()))
        w,h = int(self.width()*factor),int(self.height()*factor)
        pixels = raster(self.mesh,w,h,self.yaw,self.tilt,self.zoom,self.colour)
        painter.drawImage(self.rect(),QImage(pixels.data,w,h,3*w,QImage.Format_RGB888))

    def mousePressEvent(self,event):
        self.drag = event.pos()

    def mouseMoveEvent(self,event):
        if self.drag is not None:
            delta = event.pos()-self.drag
            self.yaw += delta.x()*.6
            self.tilt += delta.y()*.6
            self.drag = event.pos()
            self.update()

    def mouseReleaseEvent(self,event):
        self.drag = None
        self.update()

    def wheelEvent(self,event):
        self.zoom = max(.35,min(3,self.zoom*(1.15 if event.angleDelta().y()>0 else 1/1.15)))
        self.update()


class SolidDialog(QDialog):
    def __init__(self,board,operation=None):
        super().__init__(board)
        self.rows = board.items
        self.resize(960,570)
        self.setWindowTitle("Eleanor • Solid inspection")
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        heading = QLabel("ELEANOR   /   3D workshop")
        heading.setStyleSheet("font-weight:bold;color:#772846;font-size:18px")
        top.addWidget(heading,1)
        self.view = View()
        for label,slot in (("Fit",self.view.reset),("Export STL",self.export),("Back",self.reject)):
            button = QPushButton(label)
            button.clicked.connect(slot)
            top.addWidget(button)
            if label=="Export STL":
                self.save = button
                button.setObjectName("primary")
        body = QHBoxLayout()
        root.addLayout(body,1)
        body.addWidget(self.view,1)
        panel = QWidget()
        panel.setFixedWidth(278)
        body.addWidget(panel)
        side = QVBoxLayout(panel)
        side.setContentsMargins(0,0,0,0)
        self.profile = QComboBox()
        for i,row in enumerate(self.rows):
            if row[0] in solids.OUTLINES:
                self.profile.addItem("%d · %s · %s"%(i+1,row[0],drawing.size(row)),i)
        self.profile.setCurrentIndex(max(0,self.profile.findData(board.pick.currentIndex()-1)))
        side.addWidget(self.profile)
        self.mode = QComboBox()
        self.mode.addItems(["Extrude","Revolve 360°"])
        side.addWidget(self.mode)
        self.param = QDoubleSpinBox()
        self.param.setDecimals(3)
        self.param.setRange(0,2000)
        self.param.setKeyboardTracking(False)
        side.addWidget(self.param)
        self.label = QLabel("Through-holes • select cuts")
        side.addWidget(self.label)
        self.cuts = QListWidget()
        self.cuts.setMinimumHeight(52)
        side.addWidget(self.cuts,1)
        self.material = QComboBox()
        self.material.addItems(drawing.DENSITIES)
        side.addWidget(self.material)
        self.density = QDoubleSpinBox()
        self.density.setDecimals(3)
        self.density.setRange(.001,100)
        self.density.setPrefix("Density  ")
        self.density.setSuffix(" g/cm³")
        side.addWidget(self.density)
        self.report = QLabel()
        self.report.setStyleSheet("background:#eee6db;padding:6px;font-weight:bold")
        self.report.setWordWrap(True)
        side.addWidget(self.report)
        root.addWidget(QLabel("Drag to rotate  •  Wheel to zoom  •  STL in mm  •  Estimate assumes fully dense material"))
        self.profile.currentIndexChanged.connect(self.configure)
        self.mode.currentIndexChanged.connect(self.configure)
        self.param.valueChanged.connect(self.build)
        self.cuts.itemChanged.connect(self.build)
        self.material.currentTextChanged.connect(self.set_material)
        self.density.valueChanged.connect(self.summary)
        self.set_material(self.material.currentText())
        self.configure()
        if operation is not None:
            use = QPushButton("Use settings")
            use.setObjectName("primary")
            top.insertWidget(1,use)
            use.clicked.connect(self.accept)
            self.use = use
            self.use.setEnabled(self.save.isEnabled())
            if operation:
                self.profile.setCurrentIndex(self.profile.findData(operation["profile"]))
                self.mode.setCurrentIndex(int(operation["mode"]=="revolve"))
                self.param.setValue(operation["parameter"])
                self.cuts.blockSignals(True)
                for j in range(self.cuts.count()):
                    item = self.cuts.item(j)
                    if item.data(Qt.UserRole) in operation["cuts"]:
                        item.setCheckState(Qt.Checked)
                self.cuts.blockSignals(False)
                density = operation["density"]
                self.material.setCurrentText(next((k for k,v in drawing.DENSITIES.items()
                                                   if v==density), "Custom"))
                self.density.setValue(density)
                self.build()

    def operation(self):
        cuts = [self.cuts.item(i) for i in range(self.cuts.count())]
        return dict(profile=self.profile.currentData(),mode="revolve" if self.mode.currentIndex() else "extrude",
                    parameter=self.param.value(), density=self.density.value(),
                    cuts=[item.data(Qt.UserRole) for item in cuts if item.checkState()==Qt.Checked])

    def configure(self,*_):
        i = self.profile.currentData()
        if i is None:
            self.save.setEnabled(False)
            self.report.setText("Draw a rectangle, circle, rounded rectangle or band first.")
            return
        row = self.rows[i]
        band = row[0]=="Band"
        rev = self.mode.currentIndex()==1
        self.param.blockSignals(True)
        self.param.setPrefix("Axis X  " if rev else "Depth  ")
        self.param.setSuffix(" mm")
        self.param.setValue(0 if rev else row[9] if band else 8)
        self.param.blockSignals(False)
        if band:
            d = row[10]
            self.material.setCurrentText(next((k for k,v in drawing.DENSITIES.items() if d==v),"Custom"))
            self.density.setValue(d)
        self.cuts.blockSignals(True)
        self.cuts.clear()
        for j,other in enumerate(self.rows):
            if not rev and j!=i and other[0] in solids.CUTS:
                item = QListWidgetItem("%d · %s · %s"%(j+1,other[0],drawing.size(other)))
                item.setData(Qt.UserRole,j)
                item.setCheckState(Qt.Unchecked)
                self.cuts.addItem(item)
        self.cuts.blockSignals(False)
        self.cuts.setVisible(not rev)
        self.label.setText("Axis is vertical, left of section." if rev else
                           "Bore included • extra cuts" if band else "Through-holes • select cuts")
        self.build()

    def set_material(self,name):
        self.density.setEnabled(name=="Custom")
        if name!="Custom":
            self.density.setValue(drawing.DENSITIES[name])
        self.view.colour = (226,144,95) if name=="Copper" else (209,220,229)
        self.view.update()

    def build(self,*_):
        self.view.mesh = None
        if hasattr(self,"use"):
            self.use.setEnabled(False)
        self.save.setEnabled(False)
        self.view.update()
        if self.profile.currentData() is None:
            return
        row = self.rows[self.profile.currentData()]
        try:
            if self.mode.currentIndex():
                mesh = solids.revolve(row,self.param.value())
            else:
                selected = [self.cuts.item(j) for j in range(self.cuts.count())]
                cuts = [self.rows[item.data(Qt.UserRole)] for item in selected if item.checkState()==Qt.Checked]
                mesh = solids.extrude(row,self.param.value(),cuts)
        except (ValueError,ImportError) as exc:
            self.report.setText(str(exc))
            return
        self.view.mesh = mesh
        self.save.setEnabled(True)
        if hasattr(self,"use"):
            self.use.setEnabled(True)
        self.summary()

    def summary(self,*_):
        mesh = self.view.mesh
        if mesh is not None:
            self.report.setText("%.2f × %.2f × %.2f mm\n%.2f mm³   •   ≈ %.2f g" %
                                (*mesh.size,mesh.volume,mesh.mass(self.density.value())))

    def export(self):
        if self.view.mesh is None:
            return
        name,_ = QFileDialog.getSaveFileName(self,"Save private solid","Eleanor.stl","STL (*.stl)")
        if name:
            try:
                with Path(name).open("xb") as stream:
                    stream.write(self.view.mesh.stl())
            except OSError:
                self.report.setText("Use a new writable file name.")
