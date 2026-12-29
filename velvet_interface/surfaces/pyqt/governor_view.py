# SPDX-License-Identifier: GPL-3.0-only
from copy import deepcopy
import math
import time
from PyQt5.QtCore import Qt,QTimer,QPointF,QRectF
from PyQt5.QtGui import QPainter,QColor,QPen,QPolygonF,QFont
from PyQt5.QtWidgets import (QDialog,QWidget,QLabel,QHBoxLayout,QVBoxLayout,QDoubleSpinBox,
                            QSpinBox,QFileDialog,QMessageBox,QSlider,QPushButton)
from velvet_interface import governor

MINT,GOLD,BLUE,WHITE = "#55e1bc","#ffc066","#7dbffa","#e4f1fd"


class Graph(QWidget):
    def __init__(self,d):
        super().__init__()
        self.d = d

    def paintEvent(self,event):
        d = self.d
        c = d.c
        n = d.slider.value()
        i = min(n,len(c.rows)-1)
        f = c.rows[i]
        u = c.openings[i]
        w,h = self.width(),self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#0b2030"))

        def text(x,y,t,color=WHITE,size=12):
            font=QFont("DejaVu Sans")
            font.setPixelSize(size)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QPointF(x,y),t)

        def line(x,y,a,b,color="#345065",width=1):
            p.setPen(QPen(QColor(color),width,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(QPointF(x,y),QPointF(a,b))

        def rect(x,y,width,height,color):
            p.fillRect(QRectF(x,y,width,height),QColor(color))

        text(15,25,"%.3f s"%(min(n/1000,max(c.base[-1].time,c.rows[-1].time))),size=15)
        text(w*.17,25,"%.2f rpm"%f.rpm,MINT,17)
        text(w*.36,25,"Throttle   %.1f%%"%(100*u),GOLD,14)
        text(w*.59,25,"Load   %.2f N·m"%f.load,size=14)
        text(w*.8,25,f.state,MINT if f.rpm else GOLD,14)
        line(0,39,w,39)
        x = w*.14
        y = 89
        length = min((h-188)/2.6,w*.102)
        lift = f.rpm**2/(f.rpm**2+c.target**2)
        angle = math.radians(12+64*lift)
        radius = length*math.sin(angle)
        drop = length*math.cos(angle)
        sleeve = y+2*drop
        text(15,61,"FLYBALLS   /   schematic","#abc6da",11)
        line(x,y-14,x,y+2*length+7,"#7997a9",6)
        for sign in (-1,1):
            tip = x+sign*radius
            line(x,y,tip,y+drop,BLUE,4)
            line(tip,y+drop,x,sleeve,"#b4cddf",3)
            p.setPen(QPen(QColor(WHITE),1))
            p.setBrush(QColor("#c07b30"))
            p.drawEllipse(QPointF(tip,y+drop),10,10)
        p.setBrush(Qt.NoBrush)
        rect(x-14,sleeve-5,28,10,MINT)
        rect(x-11,y-4,22,8,BLUE)
        text(16,h-101,"Valve opening",GOLD)
        rect(16,h-90,2*x-32,8,"#385367")
        rect(16,h-90,(2*x-32)*u,8,GOLD)
        x0,x1,y0,y1 = w*.335,w-23,h-99,83
        text(x0,62,"Governed",MINT)
        text(x0+104,62,"Full throttle",BLUE)
        text(x0+220,62,"Target  %d rpm"%c.target,GOLD)
        text(x1-79,62,"Load at 4 s",size=11)
        def point(t,v):
            return QPointF(x0+(x1-x0)*t/8,y0-(y0-y1)*v/d.peak)
        for j in range(5):
            a=point(2*j,d.peak*j/4)
            line(x0,a.y(),x1,a.y())
            text(x0-34,a.y()+4,"%g"%(d.peak*j/4),"#b4c9db",11)
            text(a.x()-9,y0+17,"%d s"%(2*j),size=11)
        line(x0,point(0,c.target).y(),x1,point(0,c.target).y(),GOLD)
        line((x0+x1)/2,y0,(x0+x1)/2,y1,"#ac885e")
        for rows,color in ((c.base,BLUE),(c.rows,MINT)):
            end = min(n,len(rows)-1)
            for k,col in ((len(rows)-1,"#385669"),(end,color)):
                pts = [point(r.time,r.rpm) for r in rows[:k:10]]
                pts.append(point(rows[k].time,rows[k].rpm))
                p.setPen(QPen(QColor(col),2))
                p.drawPolyline(QPolygonF(pts))
            p.setPen(QPen(QColor(color),6))
            p.drawPoint(point(rows[end].time,rows[end].rpm))
        rect(0,h-65,w,65,"#143448")
        text(15,h-41,"MEAN ABSOLUTE SPEED ERROR    /    4–8 s",size=11)
        text(15,h-17,"Final second average",size=12)
        for j,(mode,values,color) in enumerate(d.stats):
            left = w*(.4+.31*j)
            error = values["post_step_mean_absolute_error_rpm"]
            text(left,h-41,mode,color)
            text(left+90,h-41,"%.2f rpm"%error if error is not None else "Incomplete",color)
            text(left,h-17,"%.2f rpm"%values["final_second_mean_rpm"] if error is not None else values["outcome"],color,15)
        p.end()


class GovernorDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.cfg=deepcopy(owner.cfg)
        self.study=owner.study
        self.baseline=owner.frames
        self.resize(960,560)
        self.setWindowTitle("Eleanor • Governor")
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        root=QVBoxLayout(self)
        def row():
            r=QHBoxLayout()
            root.addLayout(r)
            return r
        def button(r,t,f):
            b=QPushButton(t)
            b.clicked.connect(f)
            r.addWidget(b)
            return b
        top=row()
        title=QLabel("ELEANOR  /  Governor")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        button(top,"CSV",lambda:self.export(False))
        button(top,"Report",lambda:self.export(True))
        button(top,"Apply",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        controls=row()
        s=self.cfg.setdefault("governor",governor.settings())
        self.fields={}
        for key,title,lo,hi in (("target","Target rpm",5,200),("gain","Gain",0,4),
                                ("trim","Trim /s",0,6),("lag","Lag ms",10,500)):
            controls.addWidget(QLabel(title))
            f=QSpinBox() if key in ("target","lag") else QDoubleSpinBox()
            f.setRange(lo,hi)
            if isinstance(f,QDoubleSpinBox):
                f.setSingleStep(.1)
            f.setKeyboardTracking(False)
            f.setValue(s[key])
            self.fields[key]=f
            controls.addWidget(f)
        self.graph=Graph(self)
        self.graph.setMinimumHeight(300)
        root.addWidget(self.graph,1)
        bar=row()
        self.play=button(bar,"Play",self.toggle)
        self.slider=QSlider(Qt.Horizontal)
        self.slider.sliderPressed.connect(self.pause)
        self.slider.valueChanged.connect(lambda _:self.graph.update())
        bar.addWidget(self.slider,1)
        button(bar,"Reset",self.reset)
        for f in self.fields.values():
            f.valueChanged.connect(self.change)
        self.change()

    def change(self):
        self.pause()
        self.cfg["governor"]={k:f.value() for k,f in self.fields.items()}
        self.c=governor.Comparison(self.cfg,self.study,self.baseline)
        self.stats=[(name,self.c.metrics(rows),color) for name,rows,color in
                    (("Governed",self.c.rows,MINT),("Full throttle",self.c.base,BLUE))]
        self.peak=20*math.ceil(max(self.c.target,*(m["peak"] for _,m,_ in self.stats))/20)
        self.slider.setRange(0,max(len(self.c.rows),len(self.baseline))-1)
        self.slider.setValue(0)
        self.play.setEnabled(self.slider.maximum()>0)
        self.graph.update()

    def export(self,report):
        self.pause()
        name,_=QFileDialog.getSaveFileName(self,"New experiment","Governor.json" if report else "Governor.csv")
        if name:
            try:
                if report:
                    self.c.report(name,self.cfg)
                else:
                    self.c.save(name)
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,"Choose a new file",str(exc))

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
