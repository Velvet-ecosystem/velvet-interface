# SPDX-License-Identifier: GPL-3.0-only
"""Planar inline slider-crank. All poses are derived from the saved assembly."""
import math
import itertools
import numpy as np
from . import assembly as a, mechanics as m


def settings(crank=0,rod=1,piston=2,radius=18.,length=72.,driver=18,driven=36,rpm=30.):
    return dict(crank=crank,rod=rod,piston=piston,radius=radius,length=length,
                driver=driver,driven=driven,rpm=rpm)


def validate(cfg,parts):
    a.require(isinstance(cfg,dict) and set(cfg)-{"valve","banks","steam","link","ports","indicator","flywheel","governor"}==set(settings()),"Invalid linkage settings.")
    ids = [cfg[k] for k in ("crank","rod","piston")]
    a.require(all(type(i) is int and 0<=i<len(parts) for i in ids) and len(set(ids))==3,
              "Select three distinct components.")
    a.require(all("mate" not in parts[i] and parts[i]["mode"]!="fastener" for i in ids),
              "Detach driven parts first. Fasteners cannot be drivers.")
    a.require(a.number(cfg["radius"],.1,1000) and a.number(cfg["length"],.1,2000)
              and cfg["length"]>cfg["radius"],"Rod length must exceed crank radius.")
    a.require(all(type(cfg[k]) is int and 1<=cfg[k]<=500 for k in ("driver","driven"))
              and a.number(cfg["rpm"],.1,300),"Invalid teeth or speed.")


    if "governor" in cfg:
        from .governor import check as check_governor
        a.require("flywheel" in cfg)
        check_governor(cfg["governor"])
    if "flywheel" in cfg:
        from .flywheel import check as check_wheel
        a.require("indicator" in cfg)
        check_wheel(cfg["flywheel"])
    if "indicator" in cfg:
        from .indicator import check as check_indicator
        a.require("ports" in cfg)
        check_indicator(cfg["indicator"])
    if "ports" in cfg:
        from .dvalve import check as check_ports
        a.require("link" in cfg)
        check_ports(cfg["ports"])
    if "link" in cfg:
        from .stephenson import check as check_link
        check_link(cfg["link"])
    if "steam" in cfg:
        from .steam import check as check_steam
        check_steam(cfg["steam"])
    if "valve" in cfg or "banks" in cfg:
        from .timing import check
        check(cfg,parts)


def saved(parts):
    refs = [(i,p["motion"]) for i,p in enumerate(parts) if "motion" in p]
    if not refs:
        return None
    a.require(len(refs)==1,"Only one linkage per assembly.")
    i,cfg = refs[0]
    validate(cfg,parts)
    a.require(i==cfg["crank"],"Linkage must belong to the selected crank.")
    return cfg


def store(parts,cfg):
    rows = [dict(p) for p in parts]
    for p in rows:
        p.pop("motion",None)
    if cfg is not None:
        validate(cfg,rows)
        rows[cfg["crank"]]["motion"] = dict(cfg)
    return rows


def speed(cfg):
    return -cfg["rpm"]*cfg["driver"]/cfg["driven"]


def solve(cfg,degrees):
    angle = math.radians(degrees)
    r,l = cfg["radius"],cfg["length"]
    x,y = r*math.cos(angle),r*math.sin(angle)
    dx = math.sqrt((l-y)*(l+y))
    return x,y,x+dx,math.degrees(math.atan2(-y,dx))


def pose(parts,meshes,cfg,degrees):
    """The crank centre and each part's Z elevation are fixed."""
    out = [dict(p) for p in parts]
    from .timing import banks
    for bank in banks(cfg):
        _position(out,parts,meshes,bank,degrees+bank["phase"])
    m.resolve(out,meshes,preview=True)
    return out


def _position(out,parts,meshes,cfg,degrees):
    c,r,s = (cfg[k] for k in ("crank","rod","piston"))
    x,y,travel,yaw = solve(cfg,degrees)
    origin = np.array(parts[c]["position"][:2])+meshes[c].size[:2]/2
    shift = np.array([cfg["valve"]["x"],cfg["valve"]["y"]])
    origin += shift
    out[c]["position"] = [*map(float,origin-meshes[c].size[:2]/2),parts[c]["position"][2]]
    out[c]["yaw"] = degrees%360
    for i,offset,rotation in ((r,((x+travel)/2,y/2),yaw),(s,(travel,0),0)):
        xy = origin+offset-meshes[i].size[:2]/2
        out[i].update(position=[*map(float,xy),parts[i]["position"][2]],yaw=rotation)


def moving(parts,cfg):
    from .timing import banks, ROLES
    ids = {b[k] for b in banks(cfg) for k in ROLES}
    for i,p in enumerate(parts):
        if p.get("mate",[-1])[0] in ids:
            ids.add(i)
    return ids


def scan(parts,meshes,cfg,step=5):
    """Yield one sample at a time so the UI can cancel or yield between poses."""
    validate(cfg,parts)
    a.require(type(step) is int and step in (1,2,5,10,15))
    dynamic = moving(parts,cfg)
    fixed = {i:m.slabs(p,meshes[i]) for i,p in enumerate(parts) if i not in dynamic}
    cache = {}
    for deg in range(0,360,step):
        current = pose(parts,meshes,cfg,deg)
        slabs = dict(fixed)
        for i in dynamic:
            slabs[i] = m.slabs(current[i],meshes[i])
        hits,unknown,touches = [],[],[]
        for pair in itertools.combinations(range(len(parts)),2):
            i,j = pair
            if pair not in cache:
                state,_ = m.compare(slabs[i],slabs[j])
                if i in fixed and j in fixed:
                    cache[pair] = state
            else:
                state = cache[pair]
            if state=="Interference":
                hits.append(pair)
            elif state=="Unchecked":
                unknown.append(pair)
            elif state=="Contact":
                touches.append(pair)
        yield deg,hits,unknown,touches


def example(stop=False):
    def part(name,items,z,x,y,cuts=(),depth=4):
        rows = a.drawing.rebuild(items,(160,100))
        return a.recipe(name,rows,cuts=cuts,parameter=depth,density=7.85,position=(x,y,z))
    parts = [
        part("Crank wheel",[("Circle",25,25,49,25),("Circle",25,25,29,25),
                            ("Circle",43,25,46,25)],0,6,16,[1,2]),
        part("Connecting rod",[("Rounded",5,5,89,17,6),("Circle",11,11,14,11),
                               ("Circle",83,11,86,11)],4,48,34,[1,2],3),
        part("Piston",[("Rounded",2,2,26,20,2),("Circle",14,11,17,11)],0,108,31,[1]),
        part("Upper guide",[("Rectangle",1,1,76,5)],0,65,50),
        part("Lower guide",[("Rectangle",1,1,76,5)],0,65,26),
    ]
    if stop:
        parts.append(part("Misplaced stop",[("Rectangle",1,1,6,11)],0,69,35))
    return store(parts,settings())
