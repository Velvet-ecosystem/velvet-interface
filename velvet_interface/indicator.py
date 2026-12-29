# SPDX-License-Identifier: GPL-3.0-only
"""Geometric valve events with ideal reservoirs and polytropic closed intervals."""
import csv
import math
from bisect import bisect_right
from typing import NamedTuple
from . import assembly, dvalve, timing, motion

LIMITS = dict(bore=(5,100), supply=(50,1500), exhaust=(50,1500),
              clearance=(2,30), exponent=(100,150))


def settings(bore=25,supply=400,exhaust=100,clearance=8,exponent=120):
    return dict(bore=bore,supply=supply,exhaust=exhaust,
                clearance=clearance,exponent=exponent)


def check(s):
    assembly.require(isinstance(s,dict) and set(s)==set(LIMITS))
    for k,(lo,hi) in LIMITS.items():
        assembly.require(type(s[k]) is int and lo<=s[k]<=hi)


class Reading(NamedTuple):
    angle: float
    volumes: tuple
    pressures: tuple
    force: float
    torque: float


def work(p,v,end,n):
    """J from kPa and cm³. n=0 denotes a connected reservoir."""
    if n==1:
        return .001*p*v*math.log(end/v)
    return .001*p*v*((end/v)**(1-n)-1)/(1-n)


class Cylinder:
    def __init__(self,b,s,direction,roots):
        self.b,self.direction = b,direction
        self.area = math.pi*s["bore"]**2/4
        self.swept = self.area*2*b["radius"]/1000
        self.dead = self.swept*s["clearance"]/100
        self.ends = []
        self.work = 0.
        for j in (0,1):
            rows = []
            for t,end,name in roots:
                if j!=end:
                    continue
                p = s["supply"] if name in ("Admission","Cutoff") else s["exhaust"]
                n = 0 if name in ("Admission","Release") else s["exponent"]/100
                rows.append((t,p,self.volume(t)[j],n))
            if not rows:
                # Isolated chamber, referenced to exhaust pressure at maximum volume.
                rows = [(0.,s["exhaust"],self.dead+self.swept,s["exponent"]/100)]
            else:
                for i,(_,p,v,n) in enumerate(rows):
                    self.work += work(p,v,rows[(i+1)%len(rows)][2],n)
            self.ends.append(([r[0] for r in rows],rows))

    def volume(self,t):
        z = dvalve.travel(self.b,self.direction*t)
        return self.dead+self.swept*z,self.dead+self.swept*(1-z)

    def read(self,master):
        a = (master+self.b["phase"])%360
        t = (self.direction*a)%360
        volumes = self.volume(t)
        pressures = []
        for vol,(times,rows) in zip(volumes,self.ends):
            _,p,v,n = rows[bisect_right(times,t)-1]
            pressures.append(p*(v/vol)**n)
        force = (pressures[0]-pressures[1])*self.area*.001
        x,y,slide,_ = motion.solve(self.b,a)
        # Derivative of slider position per radian in the playback direction.
        arm = -self.direction*y*(1+x/(slide-x))*.001
        return Reading(a,volumes,tuple(pressures),force,force*arm)


class Study:
    def __init__(self,cfg):
        s = cfg["indicator"]
        check(s)
        self.direction = dvalve.sense(cfg["link"])
        self.rpm = abs(motion.speed(cfg))
        roots = dvalve.edges(cfg["link"],cfg["ports"])
        self.cylinders = [Cylinder(b,s,self.direction,roots) for b in timing.banks(cfg)]
        self.work = sum(c.work for c in self.cylinders)
        self.mean = self.work/(2*math.pi)
        self.power = self.work*self.rpm/60

    def read(self,master):
        rows = [c.read(master) for c in self.cylinders]
        return rows,sum(r.torque for r in rows)

    def save(self,path):
        with open(path,"x",newline="",encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["Time s","Master deg","Cylinder","Local deg","Left cm3","Right cm3",
                        "Left kPa abs","Right kPa abs","Force N","Torque Nm","Total Nm",
                        "Total J/rev","Mean total Nm","Indicated W"])
            for i in range(360):
                m = (self.direction*i)%360
                rows,total = self.read(m)
                for j,r in enumerate(rows):
                    w.writerow([round(i/(6*self.rpm),8),m,chr(65+j),
                                *(round(x,8) for x in (r.angle,*r.volumes,*r.pressures,
                                    r.force,r.torque,total,self.work,self.mean,self.power))])
