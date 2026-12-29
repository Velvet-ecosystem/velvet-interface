# SPDX-License-Identifier: GPL-3.0-only
from copy import deepcopy
import time
from PyQt5.QtCore import Qt,QPointF,QRectF,QTimer
from PyQt5.QtGui import QPainter,QPolygonF,QColor,QPen,QFont
from PyQt5.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
                            QComboBox,QSpinBox,QDoubleSpinBox,QSlider,QFileDialog,QMessageBox)
from velvet_interface import indicator

GOLD,BLUE,MINT,WHITE = "#ffbe62","#72bcff","#53e2bd","#ecf4fa"


class Panel(QWidget):
    def __init__(self,d):
        super().__init__()
        self.d = d

    def paintEvent(self,event):
        d = self.d
        i = d.bank.currentIndex()
        rows,total = d.study.read(d.phase)
        r = rows[i]
        w,h = self.width(),self.height()
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(self.rect(),QColor("#0a2031"))

        def label(x,y,t,c=WHITE,size=12):
            font = QFont("DejaVu Sans")
            font.setPixelSize(size)
            q.setFont(font)
            q.setPen(QColor(c))
            q.drawText(QPointF(x,y),t)

        def line(a,b,c="#315064"):
            q.setPen(QPen(QColor(c),1))
            q.drawLine(a,b)

        def trace(points,c,marker):
            q.setPen(QPen(QColor(c),2))
            q.drawPolyline(QPolygonF(points))
            q.setBrush(QColor(c))
            q.setPen(QPen(QColor(WHITE),1))
            q.drawEllipse(marker,4,4)
            q.setBrush(Qt.NoBrush)

        for j,(title,value,color) in enumerate([
                ("LEFT   /   kPa abs","%.1f"%r.pressures[0],GOLD),
                ("RIGHT   /   kPa abs","%.1f"%r.pressures[1],BLUE),
                ("PISTON   /   N","%+.2f"%r.force,WHITE),
                ("CYLINDER   /   N·m","%+.3f"%r.torque,BLUE),
                ("TOTAL   /   N·m","%+.3f"%total,MINT)]):
            x = 14+j*w/5
            label(x,20,title,"#b2c9d7",11)
            label(x,48,value,color,22)
        line(QPointF(0,61),QPointF(w,61))
        label(15,83,"PRESSURE–VOLUME",WHITE,13)
        label(w*.28,83,"Left",GOLD)
        label(w*.36,83,"Right",BLUE)
        label(w*.51,83,"TORQUE   /   N·m",WHITE,13)
        label(w*.77,83,"Cylinder",BLUE)
        label(w*.90,83,"Total",MINT)
        y0,y1 = h-85,103
        left,right = 57,w*.47
        a,b = w*.5+55,w-24
        series = [rs[i] for rs,_ in d.samples]
        vmax = d.study.cylinders[i].swept+d.study.cylinders[i].dead
        pmax = max(max(r0.pressures) for r0 in series)*1.06
        tmax = max(.01,max(max(abs(t),abs(rs[i].torque)) for rs,t in d.samples)*1.07)

        def pv(v,p):
            return QPointF(left+v/vmax*(right-left),y0-p/pmax*(y0-y1))

        def shaft(deg,t):
            return QPointF(a+deg/360*(b-a),(y0+y1)/2-t/tmax*(y0-y1)/2)

        for j in range(5):
            pct = j/4
            y = y0-pct*(y0-y1)
            line(QPointF(left,y),QPointF(right,y))
            line(QPointF(a,y),QPointF(b,y),"#7892a1" if j==2 else "#315064")
            label(6,y+4,"%.4g"%(pct*pmax),"#a7c6d8",10)
            label(a-48,y+4,"%.3g"%((2*pct-1)*tmax),"#a7c6d8",10)
            label(left+pct*(right-left)-10,y0+16,"%.3g"%(pct*vmax),size=10)
            label(a+pct*(b-a)-10,y0+16,"%d°"%(90*j),size=10)
        for j,color in enumerate((GOLD,BLUE)):
            trace([pv(v.volumes[j],v.pressures[j]) for v in series],color,
                  pv(r.volumes[j],r.pressures[j]))
        line(shaft(d.phase,tmax),shaft(d.phase,-tmax),"#a3b8c6")
        trace([shaft(j,v.torque) for j,v in enumerate(series)],BLUE,shaft(d.phase,r.torque))
        trace([shaft(j,t) for j,(_,t) in enumerate(d.samples)],MINT,shaft(d.phase,total))
        label(left,h-49,"Volume  /  cm³     •     Pressure  /  kPa abs",size=11)
        label(a,h-49,"Master  %05.1f°     •     Local  %05.1f°"%(d.phase,r.angle),size=11)
        q.fillRect(QRectF(0,h-37,w,37),QColor("#133449"))
        label(14,h-14,"ALL CYLINDERS",size=11)
        for j,t in enumerate(("%+.3f J/rev"%d.study.work,
                              "Mean   %+.3f N·m"%d.study.mean,
                              "%+.3f W"%d.study.power,
                              "Driving" if d.study.work>1e-9 else "Absorbing" if d.study.work<-1e-9 else "Balanced")):
            label(w*(.18+.21*j),h-13,t,MINT if d.study.work>=0 else GOLD,14)
        q.end()


class IndicatorDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Indicator diagrams")
        self.resize(980,560)
        self.cfg = deepcopy(owner.cfg)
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
        title = QLabel("ELEANOR  /  Indicator")
        title.setStyleSheet("font-size:17px;font-weight:bold;color:#772846")
        top.addWidget(title,1)
        self.bank = QComboBox()
        self.bank.addItems([owner.bank.itemText(i) for i in range(owner.bank.count())])
        self.bank.setCurrentIndex(owner.bank.currentIndex())
        top.addWidget(self.bank)
        button(top,"Flywheel",self.flywheel)
        button(top,"CSV",self.export)
        button(top,"Apply",self.accept).setObjectName("primary")
        button(top,"Back",self.reject)
        controls = row()
        self.fields = {}
        s = self.cfg.setdefault("indicator",indicator.settings())
        for k,label in zip(indicator.LIMITS,("Bore mm","In kPa","Out kPa","Clear %","n")):
            controls.addWidget(QLabel(label))
            lo,hi = indicator.LIMITS[k]
            if k=="exponent":
                f = QDoubleSpinBox()
                f.setRange(lo/100,hi/100)
                f.setSingleStep(.05)
                f.setValue(s[k]/100)
            else:
                f = QSpinBox()
                f.setRange(lo,hi)
                f.setValue(s[k])
            f.setKeyboardTracking(False)
            controls.addWidget(f)
            self.fields[k] = f
        self.panel = Panel(self)
        self.panel.setMinimumHeight(274)
        root.addWidget(self.panel,1)
        self.note = QLabel()
        root.addWidget(self.note)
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
        self.bank.currentIndexChanged.connect(lambda _:self.panel.update())
        self.change()

    def flywheel(self):
        from .wheel_view import WheelDialog
        self.pause()
        dlg = WheelDialog(self)
        try:
            if dlg.exec_():
                self.cfg["flywheel"] = dlg.cfg["flywheel"]
                if "governor" in dlg.cfg:
                    self.cfg["governor"] = dlg.cfg["governor"]
        finally:
            dlg.deleteLater()

    def change(self):
        self.pause()
        self.cfg["indicator"] = {k:round(f.value()*(100 if k=="exponent" else 1))
                                 for k,f in self.fields.items()}
        self.study = indicator.Study(self.cfg)
        self.samples = [self.study.read(i) for i in range(361)]
        self.note.setText("Ideal reservoirs   •   absolute kPa   •   lever %+d%%   •   %g rpm %s   •   indicated power only"%
                          (self.cfg["link"]["lever"],self.study.rpm,"CW" if self.study.direction<0 else "CCW"))
        self.panel.update()

    def seek(self,v):
        self.phase = v/10
        self.panel.update()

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
            self.initial = self.phase
            self.start = time.monotonic()
            self.timer.start(33)
            self.play.setText("Pause")

    def tick(self):
        rate = self.study.direction*self.study.rpm*6
        self.slider.setValue(round(10*(self.initial+(time.monotonic()-self.start)*rate))%3600)

    def done(self,result):
        self.pause()
        super().done(result)

    def export(self):
        self.pause()
        name,_ = QFileDialog.getSaveFileName(self,"New pressure table","Indicator.csv","CSV (*.csv)")
        if name:
            try:
                self.study.save(name)
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,"Choose a new file",str(exc))
