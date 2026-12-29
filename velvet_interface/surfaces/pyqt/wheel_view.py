# SPDX-License-Identifier: GPL-3.0-only
"""Interactive eight-second shaft study."""
import math
import time
from copy import deepcopy
from PyQt5.QtCore import Qt,QPointF,QRectF,QTimer
from PyQt5.QtGui import QColor,QFont,QPainter,QPen,QPolygonF
from PyQt5.QtWidgets import (QDialog,QLabel,QHBoxLayout,QVBoxLayout,QDoubleSpinBox,QSpinBox,
                             QPushButton,QSlider,QFileDialog,QMessageBox,QWidget)
from velvet_interface import flywheel as wheel

MINT,GOLD,BLUE,WHITE,RED = "#57e0bc","#ffc068","#82c4ff","#e7f4ff","#ff857d"


class Panel(QWidget):
    def __init__(self,d):
        super().__init__()
        self.d = d

    def paintEvent(self,event):
        d = self.d
        f = d.frames[d.slider.value()]
        w,h = self.width(),self.height()
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(self.rect(),QColor("#0a2031"))

        def label(x,y,t,c=WHITE,n=12):
            font = QFont("DejaVu Sans")
            font.setPixelSize(n)
            q.setFont(font)
            q.setPen(QColor(c))
            q.drawText(QPointF(x,y),t)

        def line(a,b,c="#2b475a",width=1):
            q.setPen(QPen(QColor(c),width,Qt.SolidLine,Qt.RoundCap))
            q.drawLine(a,b)

        def ring(pt,r,c,width=1):
            q.setPen(QPen(QColor(c),width))
            q.drawEllipse(pt,r,r)

        stop = f.state in ("Stalled","No start","Study limit")
        label(15,26,f.state,RED if stop else MINT,17)
        label(w*.21,26,"%.3f s"%f.time,n=16)
        label(w*.37,26,"%+.2f N·m drive"%f.drive,BLUE,14)
        label(w*.59,26,"%.2f N·m load"%f.load,GOLD,14)
        label(w*.79,26,"%.2f J stored"%f.energy,WHITE,14)
        line(QPointF(0,40),QPointF(w,40))
        cx = .155*w
        cy = (h-56)/2
        radius = min(cx-30,(h-206)/2)
        hub = QPointF(cx,cy)
        def radial(a,r):
            a = math.radians(a)
            return QPointF(cx+r*math.cos(a),cy-r*math.sin(a))
        for i in range(0,360,10):
            line(radial(i,radius+9),radial(i,radius+14 if i%30==0 else radius+11),"#6b99b5")
        ring(hub,radius,"#426581",10)
        for i in range(0,360,60):
            line(hub,radial(f.master+i,radius-5),"#5a819a",7)
        line(hub,radial(f.master,radius),GOLD,4)
        ring(radial(f.master,radius),4,GOLD,5)
        q.setBrush(QColor("#0a2031"))
        ring(hub,16,"#8db5ca",3)
        q.setBrush(Qt.NoBrush)
        label(cx-65,h-98,"%6.2f rpm"%f.rpm,MINT,21)
        label(cx-78,h-77,"%05.1f°   /   %.3f turns"%(f.master,f.turns),WHITE,13)
        x0,x1,y0,y1 = w*.36,w-24,h-99,79
        label(x0,62,"SHAFT SPEED   /   rpm",MINT)
        label(x1-154,62,"Peak   %.2f rpm"%d.peak,WHITE,13)
        def point(t,r):
            return QPointF(x0+(x1-x0)*t/8,y0-(y0-y1)*r/d.ceiling)
        for j in range(5):
            y = d.ceiling*j/4
            line(point(0,y),point(8,y))
            label(x0-36,point(0,y).y()+4,"%g"%y,"#aec9d9",11)
            label(point(2*j,0).x()-6,y0+18,"%d s"%(2*j),GOLD if j==2 else WHITE)
        line(point(4,0),point(4,d.ceiling),GOLD,1.5)
        end = d.slider.value()
        for k,color in ((len(d.frames)-1,"#54768a"),(end,MINT)):
            pts = [point(d.frames[i].time,d.frames[i].rpm) for i in range(0,k,10)]
            pts.append(point(d.frames[k].time,d.frames[k].rpm))
            q.setPen(QPen(QColor(color),2))
            q.drawPolyline(QPolygonF(pts))
        line(point(f.time,0),point(f.time,d.ceiling),WHITE)
        ring(point(f.time,f.rpm),3,MINT,4)
        line(QPointF(0,h-66),QPointF(w,h-66))
        label(14,h-45,"START FROM REST    /    %d of 360 angles have positive starting torque"%sum(d.starts))
        label(w-184,h-45,"Initial load only",GOLD)
        for a,ok in enumerate(d.starts):
            step = (w-42)/360
            q.fillRect(QRectF(20+step*a,h-35,step+.5,12),QColor(MINT if ok else RED))
        x = 20+(w-42)*d.cfg["flywheel"]["angle"]/360
        line(QPointF(x,h-39),QPointF(x,h-20),WHITE,3)
        for j in range(5):
            label(11+(w-42)*j/4,h-6,"%d°"%(90*j),WHITE,10)
        q.end()


class WheelDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Flywheel")
        self.resize(960,560)
        self.study = owner.study
        self.cfg = deepcopy(owner.cfg)
        s = self.cfg.setdefault("flywheel",wheel.settings(angle=round(owner.phase)%360))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        root = QVBoxLayout(self)

        def row():
            r = QHBoxLayout()
            root.addLayout(r)
            return r

        def button(r,t,f):
            b = QPushButton(t)
            b.clicked.connect(f)
            r.addWidget(b)
            return b

        top = row()
        title = QLabel("ELEANOR   /   Flywheel")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        top.addWidget(QLabel("CW" if self.study.direction<0 else "CCW"))
        button(top,"Governor",self.governor)
        button(top,"CSV",self.export)
        button(top,"Apply",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        self.fields = {}
        for key,label in zip(wheel.LIMITS,("Inertia kg·m²","Friction N·m","Drag N·m·s/rad",
                                         "Load N·m","At 4 s N·m","Start rpm","Angle °")):
            if key in ("inertia","load"):
                r = row()
            r.addWidget(QLabel(label))
            f = QSpinBox() if key in ("rpm","angle") else QDoubleSpinBox()
            f.setRange(*wheel.LIMITS[key])
            if isinstance(f,QDoubleSpinBox):
                f.setSingleStep(.05 if key in ("drag","inertia") else .25)
            f.setKeyboardTracking(False)
            f.setValue(s[key])
            self.fields[key] = f
            r.addWidget(f)
        self.panel = Panel(self)
        self.panel.setMinimumHeight(285)
        root.addWidget(self.panel,1)
        bar = row()
        self.play = button(bar,"Play",self.toggle)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.sliderPressed.connect(self.pause)
        self.slider.valueChanged.connect(lambda _:self.panel.update())
        bar.addWidget(self.slider,1)
        button(bar,"Reset",self.reset)
        for f in self.fields.values():
            f.valueChanged.connect(self.change)
        self.change()

    def governor(self):
        from .governor_view import GovernorDialog
        self.pause()
        dlg = GovernorDialog(self)
        try:
            if dlg.exec_():
                self.cfg["governor"] = dlg.cfg["governor"]
        finally:
            dlg.deleteLater()

    def change(self):
        self.pause()
        s = self.cfg["flywheel"] = {k:f.value() for k,f in self.fields.items()}
        self.frames = wheel.run(self.study,s)
        self.starts = wheel.starting_map(self.study,s)
        self.peak = max(f.rpm for f in self.frames)
        self.ceiling = max(20,20*math.ceil(self.peak/20))
        self.slider.setRange(0,len(self.frames)-1)
        self.slider.setValue(0)
        self.play.setEnabled(len(self.frames)>1)
        self.panel.update()

    def pause(self):
        self.timer.stop()
        self.play.setText("Play")

    def reset(self):
        self.pause()
        self.slider.setValue(0)

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        elif self.play.isEnabled():
            if self.slider.value()==self.slider.maximum():
                self.reset()
            self.start = time.monotonic()-self.slider.value()/1000
            self.timer.start(33)
            self.play.setText("Pause")

    def tick(self):
        self.slider.setValue(round((time.monotonic()-self.start)*1000))
        if self.slider.value()==self.slider.maximum():
            self.pause()

    def done(self,result):
        self.pause()
        super().done(result)

    def export(self):
        self.pause()
        name,_ = QFileDialog.getSaveFileName(self,"New shaft history","Flywheel.csv","CSV (*.csv)")
        if name:
            try:
                wheel.save(name,self.frames)
            except OSError as exc:
                QMessageBox.warning(self,"Choose a new file",str(exc))
