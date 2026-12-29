# SPDX-License-Identifier: GPL-3.0-only
from copy import deepcopy
from pathlib import Path
import os
import sys
from PyQt5.QtCore import Qt,QRectF,QPointF,QBuffer,QIODevice
from PyQt5.QtGui import QColor,QPainter,QPen,QFont,QImage,QPolygonF
from PyQt5.QtWidgets import (QApplication,QDialog,QWidget,QLabel,QComboBox,QListWidget,
    QVBoxLayout,QHBoxLayout,QPushButton,QFileDialog,QMessageBox,QInputDialog)
from velvet_interface import circuits as c

INK,WHITE,MINT,GOLD,BLUE="#0b2030","#e7eff8","#63dfbf","#ffc26b","#88c6ff"


def route(w,pins):
    a,b,via=w
    pts=[pins[a]]
    for x,y in [*via,pins[b]]:
        if pts[-1][0]!=x and pts[-1][1]!=y:
            pts.append((x,pts[-1][1]))
        if pts[-1]!=(x,y):
            pts.append((x,y))
    return pts


def paint(q,doc,selection=None,pending=None,via=()):
    q.setRenderHint(QPainter.Antialiasing)
    q.fillRect(QRectF(0,0,c.W,c.H),QColor(INK))
    def line(x,y,u,v,col=WHITE,width=3):
        q.setPen(QPen(QColor(col),width,Qt.SolidLine,Qt.RoundCap))
        q.drawLine(QPointF(x,y),QPointF(u,v))
    def dot(x,y,r,col=WHITE,fill=INK):
        q.setBrush(QColor(fill))
        q.setPen(QPen(QColor(col),2.4))
        q.drawEllipse(QPointF(x,y),r,r)
        q.setBrush(Qt.NoBrush)
    def text(x,y,s,col=WHITE,n=15):
        font=QFont("DejaVu Sans")
        font.setPixelSize(n)
        q.setFont(font)
        q.setPen(QColor(col))
        q.drawText(QRectF(x-108,y-12,216,24),Qt.AlignCenter,s)
    for x in range(0,1001,20):
        for y in range(0,601,20):
            q.fillRect(QRectF(x,y,1.7,1.7),QColor("#254155"))
    pins=c.nodes(doc)
    for i,w in enumerate(doc["wires"]):
        pts=route(w,pins)
        for a,b in zip(pts,pts[1:]):
            line(*a,*b,GOLD if selection==i else MINT,3.4)
    for ref,p in doc["parts"].items():
        q.save()
        q.translate(p["x"],p["y"])
        k=p["kind"]
        y=60 if k=="Relay" else 0
        if selection==ref:
            q.setPen(QPen(QColor(GOLD),1.8,Qt.DashLine))
            q.drawRoundedRect(QRectF(-72,-51-y,144,102+2*y),8,8)
        text(0,-34-y,ref,GOLD,18)
        text(0,35+y,p["value"],BLUE,min(15,230//len(p["value"])))
        if p["flip"]:
            q.scale(-1,1)
        if k in ("Relay","Switch"):
            line(-60,y,-19,y)
            line(19,y,60,y)
            line(-19,y,19,y if p["closed"] else y-19,GOLD)
            dot(-19,y,4)
            dot(19,y,4)
            if k=="Relay":
                line(-60,-60,-29,-60)
                line(29,-60,60,-60)
                q.drawRect(QRectF(-29,-74,58,28))
                line(-29,-46,29,-74)
                for z in range(-36,44,13):
                    line(0,z,0,z+5,"#839eb3",2)
        elif k=="Connector":
            line(-60,0,-8,0)
            line(8,0,60,0)
            line(-8,-13,-8,13,GOLD)
            line(8,-13,8,13,GOLD)
        elif k in ("Diode","LED"):
            line(-60,0,60,0)
            q.setBrush(QColor(INK))
            q.drawPolygon(QPolygonF([QPointF(-16,-15),QPointF(14,0),QPointF(-16,15)]))
            q.setBrush(Qt.NoBrush)
            line(14,-16,14,16)
            if k=="LED":
                for x in (22,34):
                    line(x,-6,x+10,-16,GOLD,2)
                    line(x+10,-16,x+4,-16,GOLD,2)
                    line(x+10,-16,x+10,-10,GOLD,2)
        elif k in ("Resistor","Fuse"):
            line(-60,0,-29,0)
            line(29,0,60,0)
            q.drawRect(QRectF(-29,-11,58,22))
            if k=="Fuse":
                line(-29,0,29,0)
        elif k=="Capacitor":
            for sign in (-1,1):
                line(sign*60,0,sign*6,0)
                line(sign*6,-17,sign*6,17)
        else:
            line(-60,0,60,0)
            dot(0,0,21)
            if k=="Lamp":
                line(-14,-14,14,14,GOLD)
                line(-14,14,14,-14,GOLD)
            else:
                line(-15,0,-7,0)
                line(6,0,16,0)
                line(11,-5,11,5)
        q.restore()
        for pin,(x,y) in c.terminals(p).items():
            dot(x,y,6,GOLD if pending==ref+"."+pin else MINT,INK)
            text(x,y-17,pin,WHITE,13)
    if pending:
        start=pins[pending]
        for pt in via:
            line(*start,pt[0],start[1],GOLD)
            line(pt[0],start[1],*pt,GOLD)
            dot(*pt,4,GOLD)
            start=pt


def png(doc):
    image=QImage(2000,1200,QImage.Format_RGB32)
    q=QPainter(image)
    q.scale(2,2)
    paint(q,doc)
    q.end()
    buf=QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not image.save(buf,"PNG"):
        raise ValueError("PNG export failed.")
    return bytes(buf.data())


class Sheet(QWidget):
    def __init__(self,d):
        super().__init__()
        self.d=d
        self.setMinimumSize(430,275)
        self.drag=None

    def transform(self):
        k=min(self.width()/c.W,self.height()/c.H)
        return k,(self.width()-c.W*k)/2,(self.height()-c.H*k)/2

    def paintEvent(self,event):
        q=QPainter(self)
        q.fillRect(self.rect(),QColor(INK))
        k,x,y=self.transform()
        q.translate(x,y)
        q.scale(k,k)
        paint(q,self.d.doc,self.d.selected,self.d.pending,self.d.via)
        q.end()

    def point(self,e):
        k,x,y=self.transform()
        return (e.x()-x)/k,(e.y()-y)/k

    def mousePressEvent(self,e):
        d=self.d
        x,y=self.point(e)
        if e.button()!=Qt.LeftButton:
            d.cancel()
            return
        if d.adding:
            d.place(x,y)
            return
        for pin,(px,py) in c.nodes(d.doc).items():
            if (x-px)**2+(y-py)**2<=14**2:
                d.pin(pin)
                return
        if d.pending:
            if len(d.via)<12:
                d.via.append([max(0,min(c.W,round(x/10)*10)),max(0,min(c.H,round(y/10)*10))])
                self.update()
            return
        for ref,p in reversed(list(d.doc["parts"].items())):
            if abs(x-p["x"])<=57 and abs(y-p["y"])<=(105 if p["kind"]=="Relay" else 45):
                d.selected=ref
                self.drag=(x-p["x"],y-p["y"],deepcopy(d.doc))
                d.refresh()
                return
        pins=c.nodes(d.doc)
        for i,w in reversed(list(enumerate(d.doc["wires"]))):
            pts=route(w,pins)
            for (a,b),(u,v) in zip(pts,pts[1:]):
                if min(a,u)-7<=x<=max(a,u)+7 and min(b,v)-7<=y<=max(b,v)+7:
                    d.selected=i
                    d.refresh()
                    return
        d.cancel()

    def mouseMoveEvent(self,e):
        if self.drag:
            x,y=self.point(e)
            dx,dy,_=self.drag
            p=self.d.doc["parts"][self.d.selected]
            p.update(self.d.coords(p["kind"],x-dx,y-dy))
            self.update()

    def mouseReleaseEvent(self,e):
        if self.drag:
            old=self.drag[2]
            self.drag=None
            if self.d.doc!=old:
                self.d.remember(old)
            self.d.refresh()


class CircuitDialog(QDialog):
    def __init__(self,parent=None,raw=None):
        super().__init__(parent)
        self.setWindowTitle("Eleanor • Circuit editor")
        self.resize(1110,640)
        self.setStyleSheet("""
        QWidget {background:#f7f3eb;color:#252739;font-size:14px}
        QPushButton,QComboBox {background:white;border:1px solid #d7cab9;min-height:32px;padding:0 7px;border-radius:5px}
        QPushButton#primary {background:#772846;color:white}
        QPushButton:disabled {color:#998e86}
        QListWidget {background:white;border:1px solid #d7cab9}
        QListWidget::item {padding:5px}
        """)
        self.doc=c.decode(raw) if raw is not None else c.blank()
        self.saved=self.data()
        self.history=[]
        self.selected=self.pending=self.adding=None
        self.via=[]
        root=QVBoxLayout(self)
        top=QHBoxLayout()
        root.addLayout(top)
        title=QLabel("ELEANOR   /   Circuits")
        title.setStyleSheet("font-size:18px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        def button(layout,title,action,primary=False):
            b=QPushButton(title)
            b.clicked.connect(lambda:self.run(action))
            if primary:
                b.setObjectName("primary")
            layout.addWidget(b)
            return b
        self.undo_button=button(top,"Undo",self.undo)
        button(top,"Open",self.load)
        button(top,"Save copy",self.save)
        self.output=QComboBox()
        self.output.addItems(["PNG","BOM","Nets","Wires"])
        top.addWidget(self.output)
        button(top,"Export",self.export)
        if parent is not None:
            button(top,"Attach",self.accept,True)
        button(top,"Back",self.reject)
        body=QHBoxLayout()
        root.addLayout(body,1)
        self.sheet=Sheet(self)
        body.addWidget(self.sheet,1)
        side=QVBoxLayout()
        body.addLayout(side)
        self.kind=QComboBox()
        self.kind.addItems(list(c.TYPES))
        self.kind.setFixedWidth(212)
        side.addWidget(self.kind)
        button(side,"Place symbol",self.add,True)
        self.value=button(side,"Edit annotation",self.annotate)
        self.flip=button(side,"Flip terminals",lambda:self.modify("flip"))
        self.contact=button(side,"Toggle contact",lambda:self.modify("closed"))
        self.delete=button(side,"Remove selected",self.remove)
        self.count=QLabel()
        side.addWidget(self.count)
        self.diagnostics=QListWidget()
        self.diagnostics.setFixedWidth(212)
        self.diagnostics.setWordWrap(True)
        side.addWidget(self.diagnostics,1)
        button(side,"Cancel selection",self.cancel)
        self.status=QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.refresh()

    def data(self):
        return c.encode(self.doc)

    def run(self,fn):
        try:
            fn()
        except (ValueError,OSError) as exc:
            self.status.setText(str(exc))

    def refresh(self):
        p=self.doc["parts"].get(self.selected)
        self.value.setEnabled(bool(p))
        self.flip.setEnabled(bool(p))
        self.contact.setEnabled(bool(p and p["kind"] in c.CONTACTS))
        self.delete.setEnabled(self.selected is not None)
        self.undo_button.setEnabled(bool(self.history))
        self.count.setText("%d symbols   /   %d wires"%(len(self.doc["parts"]),len(self.doc["wires"])))
        self.diagnostics.clear()
        issues=c.checks(self.doc)
        self.diagnostics.addItems(issues or ["No listed wiring issues"])
        if self.adding:
            msg="Click the sheet to place "+self.adding
        elif self.pending:
            msg=self.pending+" selected. Click bends, then another pin. Right-click cancels."
        elif p:
            msg=self.selected+"  •  "+p["kind"]+"  •  "+p["value"]
            if p["kind"] in c.CONTACTS:
                msg+="  •  manually "+("closed" if p["closed"] else "open")
        elif self.selected is not None:
            msg="Wire   "+" → ".join(self.doc["wires"][self.selected][:2])
        else:
            msg="Click two pins to wire. Drag a symbol to move it. Crossings do not connect. Wiring checks only."
        self.status.setText(msg)
        self.sheet.update()

    def remember(self,old):
        self.history=(self.history+[old])[-40:]

    def commit(self,doc,ref=None):
        c.encode(doc)
        self.remember(self.doc)
        self.doc=doc
        self.cancel(ref)

    def undo(self):
        if self.history:
            self.doc=self.history.pop()
            self.cancel()

    def cancel(self,ref=None):
        self.selected=ref
        self.pending=self.adding=None
        self.via=[]
        self.sheet.drag=None
        self.refresh()

    def add(self):
        self.cancel()
        self.adding=self.kind.currentText()
        self.refresh()

    def coords(self,k,x,y):
        m=120 if k=="Relay" else 60
        return dict(x=max(80,min(c.W-80,round(x/10)*10)),y=max(m,min(c.H-m,round(y/10)*10)))

    def place(self,x,y):
        doc=deepcopy(self.doc)
        k=self.adding
        prefix=c.TYPES[k][0]
        ref=next(prefix+str(i) for i in range(1,62) if prefix+str(i) not in doc["parts"])
        doc["parts"][ref]=c.component(k,**self.coords(k,x,y))
        self.run(lambda:self.commit(doc,ref))

    def pin(self,pin):
        if self.pending is None:
            self.selected=None
            self.pending=pin
            self.refresh()
        else:
            doc=deepcopy(self.doc)
            doc["wires"].append([self.pending,pin,self.via])
            self.run(lambda:self.commit(doc))

    def modify(self,key):
        doc=deepcopy(self.doc)
        p=doc["parts"][self.selected]
        p[key]=not p[key]
        self.commit(doc,self.selected)

    def annotate(self):
        doc=deepcopy(self.doc)
        p=doc["parts"][self.selected]
        value,ok=QInputDialog.getText(self,"Annotation","Label or value (24 characters)",text=p["value"])
        if ok:
            p["value"]=value.strip()
            self.commit(doc,self.selected)

    def remove(self):
        doc=deepcopy(self.doc)
        if type(self.selected) is int:
            doc["wires"].pop(self.selected)
        else:
            del doc["parts"][self.selected]
            doc["wires"]=[w for w in doc["wires"] if not any(n.startswith(self.selected+".") for n in w[:2])]
        self.commit(doc)

    def load(self):
        name,_=QFileDialog.getOpenFileName(self,"Open circuit","","Circuit (*.json)")
        if name:
            self.commit(c.read(Path(name)))

    def write(self,filename,raw):
        name,_=QFileDialog.getSaveFileName(self,"Choose a new file",filename)
        if name:
            with open(name,"xb") as f:
                f.write(raw)
            self.status.setText("Saved "+Path(name).name)
            return True

    def save(self):
        if self.write(c.FILE,self.data()) and self.parent() is None:
            self.saved=self.data()

    def export(self):
        mode=self.output.currentText()
        if mode=="PNG":
            self.write("Circuit.png",png(self.doc))
        else:
            self.write("Circuit-"+mode+".csv",c.table(self.doc,mode))

    def reject(self):
        if self.pending or self.adding:
            self.cancel()
            return
        if self.data()!=self.saved and QMessageBox.question(self,"Close circuit","Discard unattached edits?")!=QMessageBox.Yes:
            return
        super().reject()


def main():
    os.umask(0o077)
    app=QApplication(sys.argv[:1])
    raw=c.encode(c.read(Path(sys.argv[1]))) if len(sys.argv)>1 else None
    dialog=CircuitDialog(raw=raw)
    return dialog.exec_()


if __name__=="__main__":
    sys.exit(main())
