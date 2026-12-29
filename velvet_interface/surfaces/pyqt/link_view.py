# SPDX-License-Identifier: GPL-3.0-only
"""Stephenson linkage workshop."""
import time
from copy import deepcopy
from PyQt5.QtCore import Qt, QTimer, QPointF
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,
    QSpinBox,QPushButton,QSlider,QFileDialog,QMessageBox)
from velvet_interface import stephenson as link, motion, timing, dvalve
from .port_view import Ports

GOLD,BLUE,MINT,INK = "#ffbc65","#73baff","#51dfbe","#0a2031"


class Drawing(QWidget):
    def __init__(self,d):
        super().__init__()
        self.d = d
        self.key = None

    def paintEvent(self,event):
        d = self.d
        s = d.cfg["link"]
        local = (d.phase+d.banks[d.bank.currentIndex()]["phase"])%360
        p = link.solve(s,local)
        if self.key != s:
            self.trace = [link.solve(s,i).displacement for i in range(361)]
            self.key = dict(s)
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        w,h = self.width(),self.height()
        q.fillRect(self.rect(),QColor(INK))

        def text(x,y,t,c="#d5e6f2",size=12):
            f = QFont("DejaVu Sans")
            f.setPixelSize(size)
            q.setFont(f)
            q.setPen(QColor(c))
            q.drawText(QPointF(x,y),t)

        def line(a,b,c,width=1):
            q.setPen(QPen(QColor(c),width,Qt.SolidLine,Qt.RoundCap))
            q.drawLine(a,b)

        def dot(a,r,c,fill=INK):
            q.setPen(QPen(QColor(c),1.5))
            q.setBrush(QColor(fill))
            q.drawEllipse(a,r,r)
            q.setBrush(Qt.NoBrush)

        text(15,22,"LOCAL   %05.1f°"%local,size=14)
        text(151,22,"Fore rod",GOLD)
        text(235,22,"Back rod",BLUE)
        text(324,22,"Die block",MINT)
        text(w-286,22,"Valve  %+.2f mm"%p.displacement,"#ffffff",14)
        text(w-136,22,"Travel  %.2f mm"%(max(self.trace)-min(self.trace)),MINT,13)
        area = w*.69
        y0 = (h+18)/2
        k = min((area-35)/(s["rod"]+55),(h-56)/112)
        x0 = (area-k*(s["rod"]+12))/2
        def xy(t):
            return QPointF(x0+t[0]*k,y0-t[1]*k)
        for n in range(-5,6):
            line(xy((-16,n*10)),xy((s["rod"]+24,n*10)),"#244358" if n else "#527083")
        for n in range(-1,s["rod"]//10+3):
            line(xy((10*n,-50)),xy((10*n,50)),"#173749")
        dot(xy((0,0)),16*k,"#4b758f","#113248")
        for pin,end,c in ((p.reverse,p.bottom,BLUE),(p.forward,p.top,GOLD)):
            dot(xy(pin),8*k,c)
            line(xy(pin),xy(end),c,5)
            dot(xy(pin),4,c)
        dot(xy((0,0)),4,"#ffffff")
        points = QPolygonF([xy(t) for t in link.arc(s,p)])
        for width,c in ((14,"#b4c7d4"),(7,INK)):
            q.setPen(QPen(QColor(c),width,Qt.SolidLine,Qt.RoundCap))
            q.drawPolyline(points)
        dot(xy(p.top),5,GOLD)
        dot(xy(p.bottom),5,BLUE)
        line(xy(p.die),xy((p.die[0]+20,0)),MINT,5)
        dot(xy(p.die),6,MINT,MINT)
        text(15,h-12,"10 mm grid     /     Fixed die station     /     Master %05.1f°"%d.phase)
        line(QPointF(area,36),QPointF(area,h-10),"#385368")
        a,b = area+18,w-18
        mid = h*.47
        scale = (h-135)/16
        def pt(i,v):
            return QPointF(a+(b-a)*i/360,mid-v*scale)
        text(a,53,"VALVE TRAVEL    /    mm")
        for v in (0,s["lap"],-s["lap"]):
            line(pt(0,v),pt(360,v),"#47667b" if not v else "#b88e63")
        q.setPen(QPen(QColor(MINT),2))
        q.drawPolyline(QPolygonF([pt(i,v) for i,v in enumerate(self.trace)]))
        line(pt(local,8),pt(local,-8),"#f8e9cc")
        dot(pt(local,p.displacement),4,"white",GOLD)
        text(a,h-54,"0°")
        text((a+b)/2-14,h-54,"180°")
        text(b-29,h-54,"360°")
        text(a,h-32,"Uncovered beyond lap",GOLD)
        text(a,h-12,"L  %.2f mm      R  %.2f mm"%(p.left,p.right))
        q.end()


class LinkDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Stephenson link")
        self.resize(960,550)
        self.cfg = deepcopy(owner.cfg)
        self.banks = timing.banks(self.cfg)
        s = self.cfg.setdefault("link",link.settings())
        self.phase = owner.phase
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
        title = QLabel("ELEANOR   /   Stephenson link")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        self.bank = QComboBox()
        self.bank.addItems(["Cylinder "+chr(65+i) for i in range(len(self.banks))])
        top.addWidget(self.bank)
        self.switch = button(top,"D-valve",self.switch_view)
        button(top,"CSV",self.export)
        button(top,"Apply",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        fields = row()
        self.fields = {}
        for key in ("throw","advance","rod","span","lap"):
            fields.addWidget(QLabel(key.title()))
            f = QSpinBox()
            f.setRange(*link.LIMITS[key])
            f.setSuffix("°" if key=="advance" else " mm")
            f.setValue(s[key])
            self.fields[key] = f
            fields.addWidget(f)
        self.portbar = QWidget()
        portrow = QHBoxLayout(self.portbar)
        portrow.setContentsMargins(0,0,0,0)
        root.addWidget(self.portbar)
        self.portfields = {}
        v = self.cfg.get("ports",dvalve.settings())
        for key,label,lo,hi in (("width","Port width",1,6),("inside","Exhaust lap",0,3)):
            portrow.addWidget(QLabel(label))
            field = QSpinBox()
            field.setRange(lo,hi)
            field.setSuffix(" mm")
            field.setValue(v[key])
            self.portfields[key] = field
            portrow.addWidget(field)
            field.valueChanged.connect(self.change)
        button(portrow,"Events CSV",lambda:self.export(True))
        button(portrow,"Pressure",self.pressure)
        self.show_ports = False
        self.portbar.hide()
        self.ports = Ports(self)
        root.addWidget(self.ports,1)
        self.ports.hide()
        self.diagram = Drawing(self)
        root.addWidget(self.diagram,1)
        control = row()
        self.lever = QSlider(Qt.Horizontal)
        self.lever.setRange(-100,100)
        self.lever.setValue(s["lever"])
        button(control,"Reverse",lambda:self.lever.setValue(-100))
        control.addWidget(self.lever,1)
        button(control,"Forward",lambda:self.lever.setValue(100))
        button(control,"Mid",lambda:self.lever.setValue(0))
        self.readout = QLabel()
        self.readout.setFixedWidth(139)
        control.addWidget(self.readout)
        bar = row()
        self.play = button(bar,"Play",self.toggle)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0,3599)
        self.slider.setValue(round(self.phase*10)%3600)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        bar.addWidget(self.slider,1)
        button(bar,"Home",self.home)
        for f in self.fields.values():
            f.valueChanged.connect(self.change)
        self.lever.valueChanged.connect(self.change)
        self.bank.currentIndexChanged.connect(self.change)
        self.change()

    def pressure(self):
        from .indicator_view import IndicatorDialog
        self.pause()
        dlg = IndicatorDialog(self)
        try:
            if dlg.exec_():
                self.cfg["indicator"] = dlg.cfg["indicator"]
                if "flywheel" in dlg.cfg:
                    self.cfg["flywheel"] = dlg.cfg["flywheel"]
                if "governor" in dlg.cfg:
                    self.cfg["governor"] = dlg.cfg["governor"]
                self.bank.setCurrentIndex(dlg.bank.currentIndex())
                self.slider.setValue(dlg.slider.value())
        finally:
            dlg.deleteLater()

    def switch_view(self):
        self.show_ports = not self.show_ports
        self.switch.setText("Link" if self.show_ports else "D-valve")
        self.change()
        self.portbar.setVisible(self.show_ports)
        self.diagram.setVisible(not self.show_ports)
        self.ports.setVisible(self.show_ports)

    def change(self):
        if self.show_ports:
            self.cfg["ports"] = dvalve.settings(**{k:f.value() for k,f in self.portfields.items()})
            self.ports.update()
        self.pause()
        k = self.lever.value()
        self.cfg["link"] = link.settings(lever=k,**{key:f.value() for key,f in self.fields.items()})
        self.readout.setText("%+d%%    /    %s"%(k,"CCW" if k<0 else "CW"))
        self.diagram.update()

    def seek(self,v):
        self.phase = v/10
        self.ports.update()
        self.diagram.update()

    def home(self):
        self.pause()
        self.slider.setValue(0)

    def pause(self):
        self.timer.stop()
        self.play.setText("Play")

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        elif self.play.isEnabled():
            self.initial = self.phase
            self.start = time.monotonic()
            self.timer.start(33)
            self.play.setText("Pause")

    def tick(self):
        rate = (1 if self.lever.value()<0 else -1)*abs(motion.speed(self.cfg))*6
        self.slider.setValue(round(10*(self.initial+(time.monotonic()-self.start)*rate))%3600)

    def done(self,result):
        self.pause()
        super().done(result)

    def export(self,events=False):
        self.pause()
        filename = ("Events.csv" if events else "Ports.csv") if self.show_ports else "Link.csv"
        name,_ = QFileDialog.getSaveFileName(self,"New study table",filename,"CSV (*.csv)")
        if name:
            try:
                if self.show_ports:
                    dvalve.save(name,self.cfg,events)
                else:
                    link.save(name,self.cfg)
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,"Choose a new file",str(exc))
