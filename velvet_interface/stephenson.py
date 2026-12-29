# SPDX-License-Identifier: GPL-3.0-only
"""Rigid curved link with a specified die station and horizontal spindle."""
from math import asin, cos, sin, radians, sqrt
import csv
from typing import NamedTuple
from scipy.optimize import brentq
from . import assembly, timing

LIMITS = dict(throw=(2,7), advance=(0,30), rod=(100,160), span=(36,48),
              lap=(0,6), lever=(-100,100))


def settings(throw=6, advance=12, rod=120, span=40, lap=2, lever=100):
    return dict(throw=throw, advance=advance, rod=rod, span=span, lap=lap, lever=lever)


def check(s):
    assembly.require(isinstance(s,dict) and set(s)==set(LIMITS))
    for k,(lo,hi) in LIMITS.items():
        assembly.require(type(s[k]) is int and lo<=s[k]<=hi,"Outside link study range.")


class Pose(NamedTuple):
    forward: tuple
    reverse: tuple
    top: tuple
    bottom: tuple
    die: tuple
    tilt: float
    displacement: float
    left: float
    right: float


def solve(s, angle):
    radius = s["rod"]
    half = asin(s["span"]/(2*radius))
    station = half*s["lever"]/100

    def eccentric(sign):
        theta = radians(angle+sign*(90-s["advance"]))
        return s["throw"]*cos(theta), s["throw"]*sin(theta)

    f,r = eccentric(1),eccentric(-1)

    def ends(tilt):
        # Translate the arc vertically so its selected station stays at y=0.
        origin_y = -radius*sin(tilt+station)
        def pin(p, beta):
            y = origin_y+radius*sin(beta)
            x = p[0]+sqrt(radius**2-(y-p[1])**2)
            return (x,y)
        return pin(f,tilt+half),pin(r,tilt-half)

    def error(tilt):
        u,v = ends(tilt)
        return u[0]-v[0]+s["span"]*sin(tilt)

    # The supported dimensions bracket the upright branch within +/-60 degrees.
    tilt = brentq(error,-radians(60),radians(60),xtol=1e-13)
    u,v = ends(tilt)
    x = u[0]+radius*(cos(tilt+station)-cos(tilt+half))
    delta = x-radius
    return Pose(f,r,u,v,(x,0),tilt,delta,max(0,-delta-s["lap"]),max(0,delta-s["lap"]))


def arc(s,p):
    radius = s["rod"]
    half = asin(s["span"]/(2*radius))
    for n in range(41):
        a = p.tilt+half*(1-n/20)
        yield (p.top[0]+radius*(cos(a)-cos(p.tilt+half)),
               p.top[1]+radius*(sin(a)-sin(p.tilt+half)))


def save(path,cfg):
    s = cfg["link"]
    check(s)
    with open(path,"x",newline="",encoding="utf-8-sig") as file:
        w = csv.writer(file)
        w.writerow(["Master deg","Cylinder","Local deg",*LIMITS,"Valve mm",
                    "Left uncovered mm","Right uncovered mm","Top X","Top Y","Bottom X","Bottom Y"])
        for a in range(360):
            for i,b in enumerate(timing.banks(cfg)):
                local = (a+b["phase"])%360
                p = solve(s,local)
                w.writerow([a,chr(65+i),local,*(s[k] for k in LIMITS),
                            *(round(x,8) for x in (p.displacement,p.left,p.right,*p.top,*p.bottom))])
