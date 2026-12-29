# SPDX-License-Identifier: GPL-3.0-only
"""Interactive top view of an ideal inline mechanism."""
import csv
import math
from pathlib import Path
import time
import numpy as np
from PyQt5.QtCore import Qt,QPointF,QRectF,QTimer
from PyQt5.QtGui import QPainter,QPainterPath,QPen,QColor,QFont,QTransform
from PyQt5.QtWidgets import (QDialog,QWidget,QLabel,QVBoxLayout,QHBoxLayout,QComboBox,
    QPushButton,QSlider,QFormLayout,QSpinBox,QDoubleSpinBox,QCheckBox,QListWidget,
    QMessageBox,QFileDialog)
from velvet_interface import timing
from velvet_interface import motion as drive, assembly as a, mechanics as m, solids


def outline(p,mesh):
    path = QPainterPath()
    w,h,_ = mesh.size
    if p["mode"]=="component" and p["sketch"]["kind"] in ("Chain plate","Spur gear"):
        from velvet_interface.components import gear_loop
        d = p["sketch"]["values"]
        if "teeth" in d:
            poly = gear_loop(d)
            poly -= (poly.min(0)+poly.max(0))/2
            path.moveTo(*poly[0])
            for point in poly[1:]:
                path.lineTo(*point)
            path.closeSubpath()
        else:
            path.addRoundedRect(QRectF(-w/2,-h/2,w,h),h/2,h/2)
    elif p["mode"]!="extrude":
        path.addEllipse(QPointF(),w/2,h/2)
    else:
        poly = solids.profile(m.row_of(p),120)
        poly -= (poly.max(0)+poly.min(0))/2
        path.moveTo(*poly[0])
        for point in poly[1:]:
            path.lineTo(*point)
        path.closeSubpath()
    for x,y,d in m.bores(dict(p,position=[0,0,0],yaw=0),mesh):
        if p["mode"]=="revolve" and m.row_of(p)[0] not in ("Rectangle","Square"):
            continue
        path.addEllipse(QPointF(x-w/2,y-h/2),d/2,d/2)
    return path


def placed(path,p,mesh):
    x,y = np.asarray(p["position"][:2])+mesh.size[:2]/2
    return QTransform().translate(x,y).rotate(p.get("yaw",0)).map(path)


class Plan(QWidget):
    def __init__(self,editor):
        super().__init__()
        self.e = editor
        self.setMinimumSize(340,240)
        self.paths = [outline(p,m) for p,m in zip(editor.parts,editor.meshes)]
        self.prepare()

    def prepare(self):
        e = self.e
        self.trace = []
        self.box = QRectF()
        moving = drive.moving(e.parts,e.cfg)
        for d in range(0,360,5):
            rows = drive.pose(e.parts,e.meshes,e.cfg,d)
            for i,row in enumerate(rows):
                if i in moving or not d:
                    path = placed(self.paths[i],row,e.meshes[i])
                    self.box = self.box.united(path.boundingRect())
                    if i in moving:
                        self.trace.append(path)
        self.update()

    def paintEvent(self,event):
        e = self.e
        cfg = e.cfg
        c,r,s = (cfg[k] for k in ("crank","rod","piston"))
        pos = drive.pose(e.parts,e.meshes,cfg,e.phase)
        x,y,travel,angle = drive.solve(cfg,e.phase)
        ox,oy = np.array(pos[c]["position"][:2])+e.meshes[c].size[:2]/2
        hit = {i for pair in e.hits() for i in pair}
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w,h = self.width(),self.height()
        p.fillRect(self.rect(),QColor("#0b2030"))
        def text(x,y,label,size=13,color="#c4dbe6"):
            font = QFont("DejaVu Sans")
            font.setPixelSize(size)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QPointF(x,y),label)
        text(16,25,"PLAN    /    XY",12)
        text(w-111,26,"%06.2f°"%(e.phase%360),16,"#ffce83")
        k = min((w-50)/max(.01,self.box.width()),(h-150)/max(.01,self.box.height()))
        p.save()
        p.translate(w/2,(h-66)/2)
        p.scale(k,-k)
        p.translate(-self.box.center())
        pen = QPen(QColor("#284357"),0)
        p.setPen(pen)
        step = 10**math.floor(math.log10(42/k))
        while step*k<22:
            step *= 2
        for i in range(-int(w/(k*step))-1,int(w/(k*step))+2):
            a1 = ox+i*step
            p.drawLine(QPointF(a1,self.box.top()-5/k),QPointF(a1,self.box.bottom()+5/k))
        for i in range(-int(h/(k*step))-1,int(h/(k*step))+2):
            b1 = oy+i*step
            if self.box.top()-1 <= b1 <= self.box.bottom()+1:
                p.drawLine(QPointF(self.box.left()-12/k,b1),QPointF(self.box.right()+12/k,b1))
        if e.envelope.isChecked():
            p.setBrush(QColor(66,202,180,10))
            p.setPen(QPen(QColor(72,214,184,50),0))
            for path in self.trace:
                p.drawPath(path)
        p.setPen(QPen(QColor("#accbd2"),0,Qt.DashLine))
        p.drawLine(QPointF(self.box.left()-12/k,oy),QPointF(self.box.right()+12/k,oy))
        for i in sorted(range(len(pos)),key=lambda j:pos[j]["position"][2]+e.meshes[j].size[2]):
            color = "#80929f"
            for bank in timing.banks(cfg):
                color = {bank["crank"]:"#497ba1",bank["rod"]:"#e2a358",
                         bank["piston"]:"#57c4ae"}.get(i,color)
            p.setBrush(QColor("#ed5853" if i in hit else color))
            p.setPen(QPen(QColor("#deedf2"),1/k))
            p.drawPath(placed(self.paths[i],pos[i],e.meshes[i]))
        if hit:
            p.setBrush(Qt.NoBrush)
            for i in hit:
                p.setPen(QPen(QColor("#ffeab2"),2/k,Qt.DashLine))
                p.drawPath(placed(self.paths[i],pos[i],e.meshes[i]))
        for bank in timing.banks(cfg):
            idx = bank["crank"]
            cx,cy = np.array(pos[idx]["position"][:2])+e.meshes[idx].size[:2]/2
            dx,dy,slide,_ = drive.solve(bank,e.phase+bank["phase"])
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#e0e9f1"),0,Qt.DashLine))
            p.drawEllipse(QPointF(cx,cy),bank["radius"],bank["radius"])
            p.setPen(QPen(QColor("#fff3cb"),1.3/k))
            p.drawPolyline(QPointF(cx,cy),QPointF(cx+dx,cy+dy),QPointF(cx+slide,cy))
            for u,v in ((0,0),(dx,dy),(slide,0)):
                p.setBrush(QColor("#142c3f"))
                p.drawEllipse(QPointF(cx+u,cy+v),4/k,4/k)
        p.restore()
        p.fillRect(0,h-91,w,91,QColor("#122d40"))
        text(13,h-69,"PISTON TRAVEL    /    mm",11)
        text(13,h-39,"%0.2f"% (travel-cfg["length"]+cfg["radius"]),21,"#80e3ce")
        text(13,h-15,"Stroke %g"%(2*cfg["radius"]),12)
        def point(deg):
            t = drive.solve(cfg,deg)[2]
            return QPointF(158+(w-178)*deg/360,h-16-58*(t-cfg["length"]+cfg["radius"])/(2*cfg["radius"]))
        p.setPen(QPen(QColor("#69d9c6"),2))
        p.drawPolyline(*[point(d) for d in range(0,361,3)])
        for d,collisions,_,_ in e.results:
            if collisions:
                p.setPen(QPen(QColor("#ff7872"),2))
                p.drawPoint(point(d))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffc274"))
        p.drawEllipse(point(e.phase%360),5,5)


class MotionDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.owner = parent
        self.parts,self.meshes = parent.parts,parent.meshes
        self.cfg = drive.saved(self.parts)
        if self.cfg is None:
            free = [i for i,p in enumerate(self.parts) if "mate" not in p and p["mode"]!="fastener"]
            a.require(len(free)>=3,"Use three independent parts for the moving bodies.")
            self.cfg = drive.settings(*free[:3])
        drive.validate(self.cfg,self.parts)
        self.setWindowTitle("Eleanor • Motion study")
        self.resize(960,560)
        self.phase = 0.
        self.results = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.scanner = QTimer(self)
        self.scanner.timeout.connect(self.sample)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        title = QLabel("ELEANOR   /   Motion")
        title.setStyleSheet("font-size:18px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        def button(layout,name,slot):
            b = QPushButton(name)
            b.clicked.connect(slot)
            layout.addWidget(b)
            return b
        button(top,"Joints && gears",self.setup)
        button(top,"Valve timing",self.timing)
        button(top,"Steam",self.steam)
        button(top,"CSV",self.export)
        button(top,"Keep setup",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        row = QHBoxLayout()
        root.addLayout(row,1)
        self.envelope = QCheckBox("Motion envelope")
        self.envelope.setChecked(True)
        self.canvas = Plan(self)
        row.addWidget(self.canvas,1)
        self.envelope.toggled.connect(self.canvas.update)
        panel = QWidget()
        panel.setFixedWidth(229)
        row.addWidget(panel)
        side = QVBoxLayout(panel)
        side.setContentsMargins(0,0,0,0)
        self.info = QLabel()
        self.info.setTextFormat(Qt.PlainText)
        self.info.setStyleSheet("background:#eee6d9;padding:7px")
        side.addWidget(self.info)
        button(side,"Stephenson link",self.link)
        side.addWidget(self.envelope)
        controls = QHBoxLayout()
        side.addLayout(controls)
        self.step = QComboBox()
        self.step.addItems(["1°","2°","5°","10°","15°"])
        self.step.setCurrentIndex(2)
        self.step.currentIndexChanged.connect(self.clear)
        controls.addWidget(self.step)
        self.scanbutton = button(controls,"Scan cycle",self.scan)
        self.summary = QLabel("Cycle not scanned")
        self.summary.setWordWrap(True)
        side.addWidget(self.summary)
        self.listing = QListWidget()
        self.listing.currentRowChanged.connect(self.jump)
        side.addWidget(self.listing,1)
        bar = QHBoxLayout()
        root.addLayout(bar)
        self.play = button(bar,"Play",self.toggle)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0,3599)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        bar.addWidget(self.slider,1)
        button(bar,"Home",lambda:self.jump_to(0))
        self.readout()

    def readout(self):
        c = self.cfg
        self.info.setText("Input %g rpm   •   %d : %d teeth\nCrank %g rpm   /   clockwise\nRadius %g   •   Rod %g mm\nRod angle %.2f°" %
                          (c["rpm"],c["driver"],c["driven"],-drive.speed(c),c["radius"],c["length"],
                           drive.solve(c,self.phase)[3]))
        self.canvas.update()

    def timing(self):
        from .valve_view import ValveDialog
        self.pause()
        self.stop_scan()
        self.study(ValveDialog(self))

    def link(self):
        from .link_view import LinkDialog
        self.pause()
        self.stop_scan()
        self.study(LinkDialog(self))

    def steam(self):
        from .steam_view import SteamDialog
        self.pause()
        self.stop_scan()
        self.study(SteamDialog(self))

    def study(self,dialog):
        try:
            if dialog.exec_():
                self.cfg = dialog.cfg
                self.canvas.prepare()
                self.clear()
                self.jump_to(dialog.phase)
                self.readout()
        finally:
            dialog.deleteLater()

    def setup(self):
        self.pause()
        self.stop_scan()
        dialog = QDialog(self)
        dialog.setWindowTitle("Ideal inline mechanism • mm")
        form = QFormLayout(dialog)
        fields = {}
        for key,label in (("crank","Revolute crank"),("rod","Connecting rod"),("piston","Sliding piston")):
            field = QComboBox()
            field.addItems([p["name"] for p in self.parts])
            field.setCurrentIndex(self.cfg[key])
            fields[key] = field
            form.addRow(label,field)
        for key,label,limit in (("radius","Crank radius",1000),("length","Rod pin spacing",2000),
                                ("driver","Input teeth",500),("driven","Crank teeth",500),("rpm","Input rpm",300)):
            teeth = key in ("driver","driven")
            field = QSpinBox() if teeth else QDoubleSpinBox()
            if not teeth:
                field.setDecimals(3)
            field.setRange(1 if teeth else .1,limit)
            field.setValue(self.cfg[key])
            fields[key] = field
            form.addRow(label,field)
        apply = QPushButton("Apply")
        form.addRow(apply)
        apply.clicked.connect(dialog.accept)
        if dialog.exec_():
            cfg = {k:f.currentIndex() if isinstance(f,QComboBox) else f.value() for k,f in fields.items()}
            try:
                for key in ("valve","banks","steam","link","ports","indicator","flywheel","governor"):
                    if key in self.cfg:
                        cfg[key]=self.cfg[key]
                drive.validate(cfg,self.parts)
                old = self.cfg
                self.cfg = cfg
                try:
                    self.canvas.prepare()
                except ValueError:
                    self.cfg = old
                    self.canvas.prepare()
                    raise
                self.clear()
                self.readout()
            except ValueError as error:
                QMessageBox.warning(self,"Check linkage",str(error))
        dialog.deleteLater()

    def jump_to(self,d):
        self.pause()
        self.slider.setValue(round(d*10)%3600)

    def jump(self,index):
        if index>=0:
            self.jump_to(self.angles[index])

    def seek(self,v):
        self.phase = v/10
        self.readout()

    def tick(self):
        d = self.initial + (time.monotonic()-self.started)*6*drive.speed(self.cfg)
        self.slider.setValue(round(d*10)%3600)

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        else:
            self.initial,self.started = self.phase,time.monotonic()
            self.play.setText("Pause")
            self.timer.start(33)

    def pause(self):
        self.timer.stop()
        self.play.setText("Play")

    def clear(self):
        self.stop_scan()
        self.listing.clear()
        self.results,self.angles = [],[]
        self.summary.setText("Cycle not scanned")
        self.canvas.update()

    def stop_scan(self):
        self.scanner.stop()
        self.scanbutton.setText("Scan cycle")

    def scan(self):
        if self.scanner.isActive():
            self.stop_scan()
            self.summary.setText("Partial scan • cancelled")
            return
        self.pause()
        self.clear()
        self.increment = int(self.step.currentText()[:-1])
        self.samples = drive.scan(self.parts,self.meshes,self.cfg,self.increment)
        self.scanbutton.setText("Cancel")
        self.scanner.start(1)

    def sample(self):
        try:
            result = next(self.samples)
        except StopIteration:
            self.stop_scan()
            n = sum(bool(r[1]) for r in self.results)
            unknown = sum(bool(r[2]) for r in self.results)
            self.summary.setText("%d / %d poses with clashes\n%d poses partly unchecked" %
                                 (n,len(self.results),unknown))
            self.canvas.update()
            return
        except (ValueError,ImportError,RuntimeError) as err:
            self.clear()
            self.summary.setText("Scan unavailable")
            QMessageBox.warning(self,"Scan unavailable",str(err))
            return
        self.results.append(result)
        deg,hits,_,_ = result
        if hits:
            self.angles.append(deg)
            self.listing.addItem("%d°   •   "%deg + ", ".join("%02d / %02d"%(i+1,j+1) for i,j in hits))
        self.summary.setText("%d / %d samples"%(len(self.results),360//self.increment))

    def hits(self):
        if not self.results:
            return []
        index = round(self.phase/self.increment)%(360//self.increment)
        if index<len(self.results) and self.results[index][0]==self.phase:
            return self.results[index][1]
        return []

    def export(self):
        if self.scanner.isActive() or not self.results or len(self.results)!=360//self.increment:
            QMessageBox.information(self,"Cycle CSV","Complete a cycle scan first.")
            return
        path,_ = QFileDialog.getSaveFileName(self,"Save new report","Cycle.csv")
        if path:
            try:
                save_csv(path,self.cfg,self.results)
            except OSError as e:
                QMessageBox.warning(self,"Export failed",str(e))

    def done(self,result):
        self.pause()
        self.stop_scan()
        super().done(result)


def save_csv(path,cfg,results):
    with open(path,"x",newline="",encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Crank deg","Crank rpm","Travel mm","Rod deg","Clashes","Unchecked","Contact"])
        for deg,hits,unknown,touches in results:
            _,_,x,angle = drive.solve(cfg,deg)
            writer.writerow([deg,drive.speed(cfg),round(x-cfg["length"]+cfg["radius"],6),round(angle,6),
                             *[" | ".join("%02d/%02d"%(i+1,j+1) for i,j in pairs)
                               for pairs in (hits,unknown,touches)]])


def open_study(owner):
    a.require(len(owner.parts)>=3,"Add a crank, rod and piston or open the supplied example.")
    dialog = MotionDialog(owner)
    try:
        if dialog.exec_():
            owner.parts,owner.meshes = a.decode(a.encode(drive.store(owner.parts,dialog.cfg)))
            owner.populate(0)
    finally:
        dialog.deleteLater()


def clear_study(owner):
    owner.parts = drive.store(owner.parts,None)
    owner.populate(0)
