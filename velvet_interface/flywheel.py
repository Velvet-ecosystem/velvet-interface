# SPDX-License-Identifier: GPL-3.0-only
"""One-direction shaft dynamics using C66 indicated torque."""
import csv
from math import pi, degrees
from typing import NamedTuple
from . import assembly

LIMITS = dict(inertia=(.01,5),friction=(0,10),drag=(0,2),load=(0,20),
              after=(0,20),rpm=(0,200),angle=(0,359))
RPM = 30/pi
CAP = 300/RPM


def settings(inertia=.25,friction=.25,drag=.3,load=1,after=2,rpm=0,angle=0):
    return dict(inertia=inertia,friction=friction,drag=drag,load=load,after=after,
                rpm=rpm,angle=angle)


def check(s):
    assembly.require(isinstance(s,dict) and set(s)==set(LIMITS))
    for key,(lo,hi) in LIMITS.items():
        assembly.require(assembly.number(s[key],lo,hi))
        if key in ("rpm","angle"):
            assembly.require(type(s[key]) is int)


class Frame(NamedTuple):
    time: float
    master: float
    turns: float
    rpm: float
    drive: float
    load: float
    losses: float
    energy: float
    state: str


def starting_map(study,s):
    check(s)
    return [study.read(a)[1]>s["load"]+s["friction"]+1e-10 for a in range(360)]


def run(study,s,hz=1000,feedback=None):
    """Eight seconds. Split at the load change and stop at the first zero crossing."""
    check(s)
    inertia = s["inertia"]
    drag = s["drag"]
    omega = s["rpm"]/RPM
    theta = 0.
    def angle(rad):
        return (s["angle"]+study.direction*degrees(rad))%360
    def drive(rad):
        return study.read(angle(rad))[1]
    def frame(t,state):
        m = angle(theta)
        return Frame(t,m,theta/(2*pi),omega*RPM,drive(theta),load,
                     s["friction"]+drag*omega,.5*inertia*omega**2,state)
    load = s["load"]
    if omega==0 and drive(0)<=load+s["friction"]+1e-10:
        return [frame(0,"No start")]
    out = [frame(0,"Starting" if not omega else "Rolling")]
    dt = 1/hz
    for i in range(8*hz):
        t = i/hz
        if feedback is not None:
            feedback(omega*RPM,dt)
        load = s["load"] if i<4*hz else s["after"]
        resistance = load+s["friction"]
        accel = (drive(theta)-resistance-drag*omega)/inertia
        half = min(dt/2,omega/(-accel) if accel<0 else dt/2)
        mid = theta+half*(omega+.5*half*accel)
        a = (drive(mid)-resistance-drag*(omega+half*accel))/inertia
        speed = omega+a*dt
        if speed<=0 or speed>=CAP:
            stop = speed<=0
            limit = 0. if stop else CAP
            delta = (limit-omega)/a if a else 0.
            theta += .5*(omega+limit)*delta
            omega = limit
            out.append(frame(t+delta,"Stalled" if stop else "Study limit"))
            return out
        theta += .5*(speed+omega)*dt
        omega = speed
        if i+1==4*hz:
            load = s["after"]
        out.append(frame((i+1)/hz,"Running" if i+1<8*hz else "Still turning"))
    return out


def save(path,frames):
    with open(path,"x",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(["Time s","Master deg","Turns","RPM","Indicated Nm","Load Nm",
                    "Resistance Nm","Kinetic J","State"])
        for row in frames:
            w.writerow([*(round(v,9) for v in row[:-1]),row.state])
