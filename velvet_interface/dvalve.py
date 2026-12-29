# SPDX-License-Identifier: GPL-3.0-only
"""Outside-admission D slide. Coordinates in millimetres, positive right."""
import csv
from typing import NamedTuple
from scipy.optimize import brentq, minimize_scalar
from . import assembly, motion, timing, stephenson as link

CENTRE = 20
OUTLET = (-3,3)


def settings(width=4, inside=1):
    return dict(width=width,inside=inside)


def check(v):
    assembly.require(isinstance(v,dict) and set(v)==set(settings()))
    for k,lo,hi in (("width",1,6),("inside",0,3)):
        assembly.require(type(v[k]) is int and lo<=v[k]<=hi)


class Slide(NamedTuple):
    stem: float
    outside: tuple
    cavity: tuple
    seats: tuple
    inlet: tuple
    exhaust: tuple


def overlap(a,b):
    return max(0.,min(a[1],b[1])-max(a[0],b[0]))


def geometry(delta,s,v):
    # Invert spindle sense to preserve the C64 right-admission convention.
    x = -delta
    half = v["width"]/2
    inner = CENTRE-half-v["inside"]
    outer = CENTRE+half+s["lap"]
    seats = ((-CENTRE-half,-CENTRE+half),(CENTRE-half,CENTRE+half))
    cavity = (x-inner,x+inner)
    shell = (x-outer,x+outer)
    outlet = overlap(cavity,OUTLET)
    supply = tuple(v["width"]-overlap(port,shell) for port in seats)
    exhaust = tuple(min(overlap(port,cavity),outlet) for port in seats)
    return Slide(x,shell,cavity,seats,supply,exhaust)


def sense(s):
    return 1 if s["lever"]<0 else -1


def travel(b,a):
    x = motion.solve(b,a)[2]-b["length"]+b["radius"]
    return max(0.,min(1.,x/(2*b["radius"])))


def sample(b,s,v,master,roots=None):
    a = (master+b["phase"])%360
    p = geometry(link.solve(s,a).displacement,s,v)
    right_growing = (sense(s)*a)%360 < 180
    def state(j):
        if p.inlet[j]>1e-9:
            return "Admission"
        if p.exhaust[j]>1e-9:
            return "Exhaust"
        if roots is not None and not any(end==j and name=="Admission" for _,end,name in roots):
            return "Closed"
        return "Expansion" if bool(j)==right_growing else "Compression"
    return a,travel(b,a),p,(state(0),state(1))


def edges(s,v):
    """Find port crossings over one turn in playback order, including wrap."""
    direction = sense(s)
    def f(t):
        return link.solve(s,direction*t).displacement
    values = [f(i) for i in range(360)]
    # Add extrema between grid points so brief openings are sampled too.
    points = dict(enumerate(values))
    for i,y in enumerate(values):
        for sign in (-1,1):
            if sign*y<sign*values[i-1] and sign*y<=sign*values[(i+1)%360]:
                opt = minimize_scalar(lambda t:sign*f(t),bounds=(i-1,i+1),method="bounded")
                points[opt.x%360] = f(opt.x)
    pts = sorted(points.items())
    pts.append((360,values[0]))
    result = []
    for j,sgn in enumerate((-1,1)):
        for signed,lap,start,stop in ((sgn,s["lap"],"Admission","Cutoff"),
                                     (-sgn,v["inside"],"Release","Exhaust closes")):
            def margin(t):
                return signed*f(t)-lap-1e-9
            for (a,x),(b,y) in zip(pts,pts[1:]):
                opened = signed*y>lap+1e-9
                if (signed*x>lap+1e-9)==opened:
                    continue
                t = brentq(margin,a,b)
                result.append((t,j,start if opened else stop))
    return sorted(result)


def events(b,s,roots):
    rows = []
    for t,j,name in roots:
        a = (sense(s)*t)%360
        fraction = travel(b,a)
        swept = fraction if j==0 else 1-fraction
        growing = (t%360<180)==bool(j)
        rows.append(((a-b["phase"])%360,a,"LR"[j],name,
                     "Growing" if growing else "Shrinking",100*swept))
    return sorted(rows,key=lambda r:(sense(s)*r[0])%360)


def save(path,cfg,event_table=False):
    s,v = cfg["link"],cfg["ports"]
    link.check(s)
    check(v)
    banks = timing.banks(cfg)
    with open(path,"x",newline="",encoding="utf-8-sig") as file:
        w = csv.writer(file)
        head = ["Cylinder","Master deg","Local deg"]
        if event_table:
            w.writerow(head+["End","Event","Chamber","Swept volume %"])
            roots = edges(s,v)
            for i,b in enumerate(banks):
                for m,a,end,name,phase,percent in events(b,s,roots):
                    w.writerow([chr(65+i),round(m,6),round(a,6),end,name,phase,round(percent,6)])
            return
        w.writerow(head+["Time s","Piston %","Slide mm","L in mm","R in mm",
                         "L out mm","R out mm","Left","Right"])
        roots = edges(s,v)
        for i in range(360):
            m = (sense(s)*i)%360
            for j,b in enumerate(banks):
                a,x,p,states = sample(b,s,v,m,roots)
                w.writerow([chr(65+j),m,a,round(i/abs(6*motion.speed(cfg)),7),
                            *(round(y,7) for y in (x*100,p.stem,*p.inlet,*p.exhaust)),*states])
