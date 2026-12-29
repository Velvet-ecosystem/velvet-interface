# SPDX-License-Identifier: GPL-3.0-only
"""Double-acting cylinders and valve event strips."""
import time
from copy import deepcopy
from PyQt5.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QSpinBox, QPushButton, QSlider, QFileDialog, QMessageBox)
from velvet_interface import steam, motion, timing

COLORS = dict(zip(steam.STATES, ("#ffba61","#48d4ad","#71b8ff","#c39af1","#8999a6")))


class Diagram(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.cache = None

    def paintEvent(self, event):
        d = self.owner
        s = d.cfg["steam"]
        banks = timing.banks(d.cfg)
        key = tuple(s.items())
        if key != self.cache:
            self.runs = []
            for b in banks:
                states = [steam.sample(b, a+.5, s)[2:] for a in range(360)]
                runs = []
                for j in range(2):
                    start = 0
                    for end in range(1,361):
                        if end == 360 or states[end][j] != states[start][j]:
                            runs.append((j,start,end,states[start][j]))
                            start = end
                self.runs.append(runs)
            self.cache = key
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w,h = self.width(),self.height()

        def rect(x,y,width,height,c):
            p.fillRect(QRectF(x,y,width,height),QColor(c))

        def label(x,y,t,c="#dcebf5",size=13):
            font = QFont("DejaVu Sans")
            font.setPixelSize(size)
            p.setFont(font)
            p.setPen(QColor(c))
            p.drawText(QPointF(x,y),t)

        rect(0,0,w,h,"#0b2030")
        direction = steam.GEARS[s["gear"]]
        sign = {-1:"CW",0:"HOLD",1:"CCW"}[direction]
        label(15,24,"MASTER   %05.1f°     %s"%(d.phase,sign),"#ffffff",15)
        for j,(name,c) in enumerate(COLORS.items()):
            x = 215+j*(w-211)/5
            rect(x,14,8,8,c)
            label(x+13,23,name,c,12)
        step = (h-62)/len(banks)
        x0,span = w*.455,w*.545-24
        for i,b in enumerate(banks):
            angle,travel,left,right = steam.sample(b,d.phase,s)
            y = 39+step*i
            mid = y+step/2
            rect(0,y,w,1,"#355368")
            label(13,mid-4,chr(65+i),"#ffdc9a",19)
            label(12,mid+15,"%.1f°"%angle,size=11)
            x = 68
            width = w*.34
            bh = min(62,step*.38)
            pos = x+travel/(2*b["radius"])*width
            rect(x-5,mid-bh/2-4,width+10,bh+8,"#9bb5c6")
            rect(x,mid-bh/2,width,bh,"#102d40")
            for start,end,state in ((x,pos,left),(pos,x+width,right)):
                c = QColor(COLORS[state])
                c.setAlpha(112)
                p.fillRect(QRectF(start,mid-bh/2,end-start,bh),c)
            rect(x-15,mid-3,pos-x+15,6,"#c1d4e1")
            rect(pos-5,mid-bh/2,10,bh,"#f0f4ef")
            rect(pos-1,mid-bh/2,2,bh,"#607c8c")
            label(x,mid-bh/2-6,"L   "+left,COLORS[left],12)
            label(x+width-105,mid-bh/2-6,"R   "+right,COLORS[right],12)
            label(x,mid+bh/2+15,"Piston    %.2f / %g mm"%(travel,2*b["radius"]),"#b2cbda",11)
            for j,start,end,state in self.runs[i]:
                rect(x0+span*start/360,mid+(j-1)*bh/2+1,
                     span*(end-start)/360,bh/2-2,COLORS[state])
            for j in range(5):
                u = x0+span*j/4
                rect(u,mid-bh/2,1,bh,"#234357")
                label(u-9,mid+bh/2+15,str(90*j)+"°",size=11)
            label(x0-15,mid-bh/4+4,"L")
            label(x0-15,mid+bh/4+4,"R")
            cursor = x0+span*d.phase/360
            rect(cursor-2,mid-bh/2-6,4,bh+11,"#071723")
            rect(cursor-1,mid-bh/2-8,2,bh+15,"#ffffff")
        label(14,h-6,"Ideal port events    /    Stroke settings in %     •     Chart shows master angle     •     No pressure model","#add1de",12)
        p.end()


class SteamDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Steam distribution")
        self.resize(920,510)
        self.cfg = deepcopy(owner.cfg)
        s = self.cfg.setdefault("steam",steam.settings())
        self.phase = owner.phase
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        title = QLabel("ELEANOR   /   Steam distribution")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        self.gear = QComboBox()
        self.gear.addItems(list(steam.GEARS))
        self.gear.setCurrentText(s["gear"])
        top.addWidget(self.gear)

        def button(row,title,slot):
            b = QPushButton(title)
            b.clicked.connect(slot)
            row.addWidget(b)
            return b

        button(top,"CSV",self.export)
        button(top,"Apply",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        row = QHBoxLayout()
        root.addLayout(row)
        self.fields = {}
        for key in ("cutoff","release","compression"):
            row.addWidget(QLabel(key.title()))
            field = QSpinBox()
            field.setRange(1,99)
            field.setSuffix(" %")
            field.setValue(s[key])
            self.fields[key] = field
            row.addWidget(field)
        self.diagram = Diagram(self)
        root.addWidget(self.diagram,1)
        bar = QHBoxLayout()
        root.addLayout(bar)
        self.play = button(bar,"Play",self.toggle)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0,3599)
        self.slider.setValue(round(self.phase*10)%3600)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        bar.addWidget(self.slider,1)
        button(bar,"Home",self.home)
        self.gear.currentTextChanged.connect(self.change)
        for f in self.fields.values():
            f.valueChanged.connect(self.change)
        self.change()

    def change(self):
        self.pause()
        s = steam.settings(self.gear.currentText(),**{k:f.value() for k,f in self.fields.items()})
        self.fields["cutoff"].setMaximum(s["release"]-1)
        self.fields["release"].setMinimum(s["cutoff"]+1)
        self.cfg["steam"] = s
        self.play.setEnabled(s["gear"] != "Neutral")
        self.diagram.update()

    def seek(self,v):
        self.phase = v/10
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
        rate = steam.GEARS[self.gear.currentText()]*abs(motion.speed(self.cfg))*6
        self.slider.setValue(round(10*(self.initial+(time.monotonic()-self.start)*rate))%3600)

    def done(self,result):
        self.pause()
        super().done(result)

    def export(self):
        self.pause()
        name,_ = QFileDialog.getSaveFileName(self,"New steam event table","Steam.csv","CSV (*.csv)")
        if name:
            try:
                steam.save(name,self.cfg)
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,"Choose a new file",str(exc))
