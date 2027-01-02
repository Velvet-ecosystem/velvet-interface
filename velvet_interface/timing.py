# SPDX-License-Identifier: GPL-3.0-only
"""Ideal synchronous shafts and radial followers. All angles are degrees."""
import csv
import math
from . import assembly as a, motion as drive

ROLES = ("crank","rod","piston")


def valve(kind="Eccentric", lift=6., advance=0., duration=160., threshold=1., x=0., y=0.):
    return dict(kind=kind,lift=lift,advance=advance,duration=duration,threshold=threshold,x=x,y=y)


def banks(cfg):
    return [dict(cfg, phase=0, valve=cfg.get("valve",valve()))]+cfg.get("banks",[])


def check(cfg, parts):
    extra = cfg.get("banks",[])
    a.require(isinstance(extra,list) and len(extra)<=3,"At most four shafts.")
    used = set()
    for i,b in enumerate(banks(cfg)):
        if i:
            a.require(isinstance(b,dict) and set(b)==set(ROLES)|{"length","radius","phase","valve"})
            drive.validate(dict(drive.settings(),**{k:b[k] for k in (*ROLES,"radius","length")}),parts)
        a.require(a.number(b["phase"],-360,360))
        ids = {b[k] for k in ROLES}
        a.require(not used.intersection(ids),"Each driven part can belong to only one shaft.")
        used.update(ids)
        v = b["valve"]
        a.require(isinstance(v,dict) and set(v)==set(valve()))
        a.require(v["kind"] in ("Cam","Eccentric"))
        a.require(a.number(v["lift"],.01,100) and a.number(v["threshold"],0,100)
                  and v["threshold"]<v["lift"],"Threshold must be below peak lift.")
        a.require(a.number(v["advance"],-360,360) and a.number(v["duration"],5,360))
        a.require(all(a.number(v[k],-2000,2000) for k in ("x","y")))


def height(v, angle):
    """Flat follower on eccentric or point follower on cosine radial cam."""
    extent = 360 if v["kind"]=="Eccentric" else v["duration"]
    angle = (angle+180)%360-180
    if abs(angle)>=extent/2:
        return 0.
    return v["lift"]*(1+math.cos(2*math.pi*angle/extent))/2


def sample(b, master):
    local = (master+b["phase"])%360
    v = b["valve"]
    _,_,p,_ = drive.solve(b,local)
    h = height(v,local+v["advance"])
    return local,p-b["length"]+b["radius"],h,h>v["threshold"]+1e-10


def events(b):
    """Opening and closing in decreasing master angle, and time above threshold in degrees."""
    v = b["valve"]
    extent = 360 if v["kind"]=="Eccentric" else v["duration"]
    half = extent*math.acos(2*v["threshold"]/v["lift"]-1)/(2*math.pi)
    centre = -v["advance"]-b["phase"]
    return (centre+half)%360,(centre-half)%360,2*half


def save(path,cfg):
    with open(path,"x",encoding="utf-8-sig",newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["Master deg","Time s","Shaft","Local deg","Travel mm","Lift mm",
                         "Above threshold","Opening deg","Closing deg","Dwell deg"])
        for n in range(360):
            master = (-n)%360
            for i,b in enumerate(banks(cfg)):
                local,t,h,on = sample(b,master)
                writer.writerow([master,round(n/(-drive.speed(cfg)*6),7),i+1,local,
                                 round(t,6),round(h,6),int(on),*[round(x,6) for x in events(b)]])


def twin():
    first = drive.example()
    second = drive.example()
    for index,group in enumerate((first,second)):
        for p in group:
            p["name"] = ("A " if index==0 else "B ")+p["name"]
            p["position"][1]+=70*index
    cfg = drive.settings()
    cfg["valve"]=valve()
    cfg["banks"]=[dict(crank=5,rod=6,piston=7,length=72.,radius=18.,phase=90.,
                       valve=valve("Cam",8.,30.,180.,2.))]
    return drive.store(first+second,cfg)
