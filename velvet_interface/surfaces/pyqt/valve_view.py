# SPDX-License-Identifier: GPL-3.0-only
"""Synchronous crank and valve timing diagrams."""
from copy import deepcopy
import math
import time

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QSlider, QVBoxLayout, QWidget,
)
from velvet_interface import assembly, motion, timing


class Diagram(QWidget):
    def __init__(self,dialog):
        super().__init__()
        self.dialog=dialog
        self.setMinimumSize(530,275)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#0b2030"))
        cfg=self.dialog.cfg
        phase=self.dialog.phase
        banks=timing.banks(cfg)
        w,h=self.width(),self.height()
        height=(h-36)/len(banks)
        def text(x,y,s,color="#e1ebf3",size=13):
            f=QFont("DejaVu Sans")
            f.setPixelSize(size)
            p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(QPointF(x,y),s)
        def line(x,y,u,v,color,width=1):
            p.setPen(QPen(QColor(color),width))
            p.drawLine(QPointF(x,y),QPointF(u,v))
        text(14,23,"MASTER  %05.1f°    /    %.1f rpm CW"%(phase,-motion.speed(cfg)))
        text(w-275,23,"● Piston", "#87bdf7")
        text(w-191,23,"● Lift", "#ffcb76")
        text(w-125,23,"■ Above limit", "#65dfbb")
        for i,b in enumerate(banks):
            top=36+i*height
            compact=height<150
            v=b["valve"]
            local,stroke,lift,on=timing.sample(b,phase)
            opening,closing,dwell=timing.events(b)
            line(0,top,w,top,"#325164")
            x0=min(275,w*.36)
            x1=w-20
            y0=top+28
            y1=top+height-32
            cx=x0*.33
            cy=(y0+y1)/2
            text(14,top+19,"%s    %s   %05.1f°"%(chr(65+i),v["kind"],local),"#a2c9de",12)
            # Axial follower points to the right. Local lobe direction rotates
            # counterclockwise in mathematical coordinates.
            scale=min((y1-y0)*.43,x0*.26)
            base=max(8.,v["lift"]*1.25)
            k=scale/(base+v["lift"])
            angle=math.radians(local+v["advance"])
            p.setPen(QPen(QColor("#ffcf86"),1.5))
            p.setBrush(QColor("#945c37"))
            if v["kind"]=="Eccentric":
                e=k*v["lift"]/2
                p.drawEllipse(QPointF(cx+e*math.cos(angle),cy-e*math.sin(angle)),
                              base*k+e,base*k+e)
                p.drawEllipse(QPointF(cx+e*math.cos(angle),cy-e*math.sin(angle)),2.,2.)
            else:
                outline=QPolygonF()
                for j in range(360):
                    r=(base+timing.height(v,j))*k
                    theta=angle+math.radians(j)
                    outline.append(QPointF(cx+r*math.cos(theta),cy-r*math.sin(theta)))
                p.drawPolygon(outline)
            line(cx,cy,cx+scale*math.cos(angle),cy-scale*math.sin(angle),"#ffe6a7",2)
            p.setBrush(QColor("#0b2030"))
            p.drawEllipse(QPointF(cx,cy),3.,3.)
            contact=cx+k*(base+lift)
            tip=contact+x0*.24
            line(contact,cy,tip,cy,"#cedfea",4)
            if v["kind"]=="Eccentric":
                line(contact,cy-scale*.45,contact,cy+scale*.45,"#cedfea",3)
            else:
                p.setBrush(QColor("#ffdc96"))
                p.drawEllipse(QPointF(contact,cy),2.5,2.5)
            line(tip,cy-7,tip,cy+7,"#64dfb9" if on else "#879aaa",5)
            text(12,top+height-9,"%.2f mm    %s"%(lift,"OPEN" if on else "CLOSED"),
                 "#65dfbb" if on else "#b7c9d7",11 if compact else 13)
            text(x0,top+19,"Open %.1f°    Close %.1f°    Above %.1f°"%(opening,closing,dwell),
                 "#cde1eb",11 if compact else 12)
            def graph(angle,val):
                return QPointF(x0+(x1-x0)*angle/360,y1-val*(y1-y0))
            for degree in (0,90,180,270,360):
                x=graph(degree,0).x()
                line(x,y0,x,y1,"#355263")
                text(x-10,y1+21,str(degree)+"°","#94aebf",10)
            for f in (0,.5,1):
                line(x0,graph(0,f).y(),x1,graph(0,f).y(),"#284658")
            threshold=graph(0,v["threshold"]/v["lift"]).y()
            line(x0,threshold,x1,threshold,"#8e7657")
            lifts,pistons=QPolygonF(),QPolygonF()
            for degree in range(361):
                _,s,z,active=timing.sample(b,degree)
                lifts.append(graph(degree,z/v["lift"]))
                pistons.append(graph(degree,s/(2*b["radius"])))
                if active:
                    x=graph(degree,0).x()
                    line(x,y1+3,x,y1+7,"#65dfbb",max(1.5,(x1-x0)/350))
            for points,color in ((pistons,"#87bdf7"),(lifts,"#ffcb76")):
                p.setPen(QPen(QColor(color),2))
                p.drawPolyline(points)
            loc=graph(phase,lift/v["lift"])
            line(loc.x(),y0,loc.x(),y1,"#f7f1dc")
            p.setBrush(QColor("#ffca6e"))
            p.drawEllipse(loc,4.,4.)


class ValveDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Valve timing")
        self.resize(980,540)
        self.parts=owner.parts
        self.cfg=deepcopy(owner.cfg)
        self.cfg.setdefault("valve",timing.valve())
        self.cfg.setdefault("banks",[])
        self.phase=owner.phase
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        root=QVBoxLayout(self)
        top=QHBoxLayout()
        root.addLayout(top)
        title=QLabel("ELEANOR   /   Valve timing")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        self.choose=QComboBox()
        top.addWidget(self.choose)
        def button(row,title,slot):
            b=QPushButton(title)
            b.clicked.connect(slot)
            row.addWidget(b)
            return b
        button(top,"Edit",lambda:self.edit(False))
        button(top,"+ Shaft",lambda:self.edit(True))
        button(top,"Remove",self.remove)
        button(top,"CSV",self.export)
        button(top,"Apply",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        self.diagram=Diagram(self)
        root.addWidget(self.diagram,1)
        bar=QHBoxLayout()
        root.addLayout(bar)
        self.play=button(bar,"Play",self.toggle)
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(0,3599)
        self.slider.setValue(round(self.phase*10)%3600)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        bar.addWidget(self.slider,1)
        button(bar,"Home",self.home)
        root.addWidget(QLabel("Normalised traces • Master angle increases to the right • Open means lift exceeds the threshold"))
        self.refresh(0)

    def refresh(self,index):
        self.choose.clear()
        for i,_ in enumerate(timing.banks(self.cfg)):
            self.choose.addItem("Shaft "+chr(65+i))
        self.choose.setCurrentIndex(index)
        self.diagram.update()

    def seek(self,value):
        self.phase=value/10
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
        else:
            self.initial=self.phase
            self.started=time.monotonic()
            self.timer.start(33)
            self.play.setText("Pause")

    def tick(self):
        d=self.initial+(time.monotonic()-self.started)*6*motion.speed(self.cfg)
        self.slider.setValue(round(d*10)%3600)

    def done(self,result):
        self.pause()
        super().done(result)

    def remove(self):
        self.pause()
        index=self.choose.currentIndex()
        if not index:
            QMessageBox.information(self,"Master shaft","Keep shaft A as the master.")
            return
        self.cfg["banks"].pop(index-1)
        self.refresh(index-1)

    def edit(self,new):
        self.pause()
        banks=timing.banks(self.cfg)
        index=len(banks) if new else self.choose.currentIndex()
        if new:
            used={b[k] for b in banks for k in timing.ROLES}
            free=[i for i,p in enumerate(self.parts) if i not in used and "mate" not in p and p["mode"]!="fastener"]
            if len(free)<3 or len(banks)>=4:
                QMessageBox.information(self,"Shaft setup","Add three free components for each additional shaft. Maximum four shafts.")
                return
            b=dict(crank=free[0],rod=free[1],piston=free[2],radius=18,length=72,
                   phase=90,valve=timing.valve("Cam"))
        else:
            b=banks[index]
        dialog=QDialog(self)
        dialog.setWindowTitle("Shaft "+chr(65+index)+" • XY offsets in mm")
        layout=QVBoxLayout(dialog)
        row=QHBoxLayout()
        layout.addLayout(row)
        left,right=QFormLayout(),QFormLayout()
        row.addLayout(left)
        row.addLayout(right)
        fields={}
        for key in timing.ROLES:
            choice=QComboBox()
            choice.setFixedWidth(174)
            choice.addItems([p["name"] for p in self.parts])
            choice.setCurrentIndex(b[key])
            fields[key]=choice
            left.addRow(key.title(),choice)
        def numeric(group,key,title,value,lo,hi):
            spin=QDoubleSpinBox()
            spin.setDecimals(3)
            spin.setRange(lo,hi)
            spin.setValue(value)
            fields[key]=spin
            group.addRow(title,spin)
        numeric(left,"radius","Radius",b["radius"],.1,1000)
        numeric(left,"length","Rod length",b["length"],.1,2000)
        numeric(left,"phase","Phase °",b["phase"],-360,360)
        fields["phase"].setEnabled(index!=0)
        v=b["valve"]
        kind=QComboBox()
        kind.addItems(["Eccentric","Cam"])
        kind.setCurrentText(v["kind"])
        right.addRow("Follower drive",kind)
        for key,title,lo,hi in (("lift","Peak lift",.01,100),("threshold","Threshold",0,100),
                                ("advance","Valve offset °",-360,360),("duration","Cam arc °",5,360),
                                ("x","X shift",-2000,2000),("y","Y shift",-2000,2000)):
            numeric(right,key,title,v[key],lo,hi)
        fields["duration"].setEnabled(kind.currentText()=="Cam")
        kind.currentTextChanged.connect(lambda text:fields["duration"].setEnabled(text=="Cam"))
        apply=QPushButton("Apply shaft")
        layout.addWidget(apply)
        def update():
            row={k:f.currentIndex() for k,f in fields.items() if k in timing.ROLES}
            row.update({k:fields[k].value() for k in ("radius","length","phase")})
            row["valve"]=dict(kind=kind.currentText(),**{k:fields[k].value() for k in v if k!="kind"})
            cfg=deepcopy(self.cfg)
            if not index:
                row.pop("phase")
                cfg.update(row)
            elif new:
                cfg["banks"].append(row)
            else:
                cfg["banks"][index-1]=row
            try:
                motion.validate(cfg,self.parts)
            except ValueError as exc:
                QMessageBox.warning(dialog,"Check parameters",str(exc))
                return
            self.cfg=cfg
            dialog.accept()
        apply.clicked.connect(update)
        if dialog.exec_():
            self.refresh(index)
        dialog.deleteLater()

    def export(self):
        self.pause()
        path,_=QFileDialog.getSaveFileName(self,"New timing report","Timing.csv")
        if path:
            try:
                timing.save(path,self.cfg)
            except OSError as err:
                QMessageBox.warning(self,"Export failed",str(err))
