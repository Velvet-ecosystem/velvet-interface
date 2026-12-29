# SPDX-License-Identifier: GPL-3.0-only
from PyQt5.QtCore import QRectF, QPointF
from PyQt5.QtGui import QColor, QPainter, QFont
from PyQt5.QtWidgets import QWidget
from velvet_interface import dvalve as valve

INK, HOT, COOL, METAL = "#092032","#ffb355","#6bc1ff","#aac0ce"
COLORS = dict(Admission=HOT,Exhaust=COOL,Expansion="#5fdec2",Compression="#cba4fe")


class Ports(QWidget):
    def __init__(self,d):
        super().__init__()
        self.d = d
        self.key = None

    def paintEvent(self,event):
        d = self.d
        b = d.banks[d.bank.currentIndex()]
        s,v = d.cfg["link"],d.cfg["ports"]
        key = (dict(s),dict(v),d.bank.currentIndex())
        if self.key!=key:
            self.roots = valve.edges(s,v)
            self.rows = valve.events(b,s,self.roots)
            self.key = key
        local,x,p,states = valve.sample(b,s,v,d.phase,self.roots)
        q = QPainter(self)
        w,h = self.width(),self.height()
        q.fillRect(self.rect(),QColor(INK))
        q.setRenderHint(QPainter.Antialiasing)

        def label(u,y,t,c="#e1edf4",size=12):
            f = QFont("DejaVu Sans")
            f.setPixelSize(size)
            q.setFont(f)
            q.setPen(QColor(c))
            q.drawText(QPointF(u,y),t)

        def box(u,y,width,height,color):
            q.fillRect(QRectF(u,y,width,height),QColor(color))

        center = w*.316
        k = center/41
        def rect(a,y,b,z,color):
            box(center+a*k,y*h,(b-a)*k,(z-y)*h,color)

        label(12,20,"MASTER  %05.1f°      LOCAL  %05.1f°"%(d.phase,local))
        label(center*2-138,20,"Slide  %+.2f mm"%p.stem,"#ffffff",14)
        rect(-39,.125,39,.405,"#68432a")
        label(14,h*.125+14,"Supply",HOT,11)
        rect(-39,.405,39,.48,METAL)
        # Section through a valve with two lands and a connected exhaust recess.
        rect(-39,.26,p.outside[0],.405,HOT)
        rect(p.outside[1],.26,39,.405,HOT)
        rect(p.outside[0],.225,p.outside[1],.405,METAL)
        rect(p.cavity[0],.29,p.cavity[1],.405,"#256797")
        rect(p.stem-.18,.18,p.stem+.18,.29,"#ffffff")
        rect(-3,.405,3,.535,COOL)
        label(center-23,h*.535+12,"Exhaust",COOL,11)
        for j,(a,b0) in enumerate(p.seats):
            rect(a,.405,b0,.69,"#254359")
            status = states[j]
            color = COLORS.get(status,"#91a6b9")
            rect(a,.48,b0,.69,color)
            if p.inlet[j]>0:
                rect(a if j==0 else b0-p.inlet[j],.405,
                     a+p.inlet[j] if j==0 else b0,.48,HOT)
            if p.exhaust[j]>0:
                rect(b0-p.exhaust[j] if j==0 else a,.405,
                     b0 if j==0 else a+p.exhaust[j],.48,COOL)
            rect(-35 if not j else a,.625,b0 if not j else 35,.665,color)
            rect(-35 if not j else 33,.625,-33 if not j else 35,.74,color)
            u = 13 if not j else 2*center-161
            label(u,h-25,"LR"[j]+"    "+status,color,13)
            label(u,h-8,"In %.2f   Out %.2f mm"%(p.inlet[j],p.exhaust[j]),size=11)
        y = h*.7
        height = max(18,h*.3-39)
        box(center-36*k,y,72*k,height,METAL)
        length = 66*k
        piston = center-33*k+x*length
        box(center-35*k,y+3,piston-center+35*k,height-6,COLORS.get(states[0],"#91a6b9"))
        box(piston,y+3,center+35*k-piston,height-6,COLORS.get(states[1],"#91a6b9"))
        box(center-39*k,y+height/2-2,piston-center+39*k,4,INK)
        box(piston-k,y,2*k,height,INK)
        label(center-47,h-14,"Travel  %.1f%%"%(100*x))
        u = center*2+5
        box(u,8,1,h-16,"#365067")
        label(u+12,21,"CUTOFF    /    stroke","#5fdec2",13)
        for j,end in enumerate("LR"):
            vals = [("%.2f%%"%r[5]) for r in self.rows if r[2]==end and r[3]=="Cutoff"]
            label(u+12+j*(w-u)/2,44,end+"   "+(" / ".join(vals) or "None"),"#ffffff",14)
        label(u+12,65,"Master",size=11)
        label(u+80,65,"End   Event",size=11)
        step = min(23,(h-94)/max(8,len(self.rows)))
        for i,(a,_,end,name,_,_) in enumerate(self.rows):
            yy = 67+(i+1)*step
            label(u+12,yy,"%05.1f°"%a,size=11)
            label(u+81,yy,end)
            label(u+111,yy,name,HOT if name in ("Admission","Cutoff") else COOL,11)
        label(u+12,h-7,"Geometric events   /   no pressure model","#93bacd",11)
        q.end()
