# SPDX-License-Identifier: GPL-3.0-only
"""Vendor-neutral component templates. Nominal layout geometry in mm."""
import json
import math
import numpy as np
from . import assembly as a, solids
from .wearable_shelf import unique

FORMAT = "eleanor.component.1"
CATALOG = {
    "Bearing": dict(bore=8, outside=22, width=7),
    "Shaft": dict(diameter=8, length=60),
    "Spur gear": dict(teeth=24, module=1.5, bore=8, width=8),
    "Pulley": dict(outside=42, bore=8, width=14, groove=4),
    "Spring": dict(mean=16, wire=2, pitch=5, turns=6),
    "Chain plate": dict(pitch=16, width=10, bore=4, thickness=2),
    "Headed pin": dict(diameter=4, length=22, head=8, height=3),
    "Washer": dict(outside=16, bore=8.4, width=1.6),
    "Spacer": dict(outside=14, bore=8.2, width=12),
    "Flanged bush": dict(outside=12, bore=8, width=14, flange=18, lip=2),
}
NOTES = {
    "Bearing":"Bearing envelope with recessed faces. No rolling elements.",
    "Spur gear":"Trapezoidal teeth for layout only. No involute or mesh verification.",
    "Spring":"Open-ended helix. No load, stress or coil-bind model.",
    "Pulley":"Single V groove. Belt profile and fit are unverified.",
    "Chain plate":"One roller-chain side plate. Pitch measures hole spacing.",
    "Headed pin":"Plain cylindrical head and shank. No threads.",
    "Flanged bush":"Width includes the flange.",
}
DENSITIES = {"Steel":7.85,"Aluminium":2.70,"Brass":8.50,"Polymer":1.20}


def spec(kind,values=None,density=7.85):
    a.require(type(kind) is str and kind in CATALOG,"Unknown component.")
    d = dict(CATALOG[kind]) if values is None else values
    a.require(type(d) is dict and set(d)==set(CATALOG[kind]))
    a.require(a.number(density,.001,100))
    for k,x in d.items():
        if k in ("teeth","turns"):
            lo,hi = (8,96) if k=="teeth" else (1,12)
            a.require(type(x) is int and lo<=x<=hi)
        else:
            a.require(a.number(x,.1,500),"Use 0.1–500 mm.")
    return dict(schema=FORMAT,kind=kind,values=dict(d),density=density)


def encode(s):
    mesh(s)
    return json.dumps(s,allow_nan=False,indent=2).encode()


def decode(raw):
    a.require(len(raw)<=4096,"Part file exceeds 4 KiB.")
    try:
        s = json.loads(raw.decode(),object_pairs_hook=unique)
        mesh(s)
        return s
    except (RecursionError,TypeError,IndexError,KeyError,OverflowError) as exc:
        raise ValueError("Malformed component file.") from exc


def part(s,name=None):
    k,d = s["kind"],s["values"]
    p = dict(name=name or k,mode="component",position=[0,0,0],density=s["density"],
             sketch=s,profile=0,cuts=[],parameter=0)
    if k=="Headed pin":
        p.update(mode="fastener",sketch=None,parameter=d["length"],
                 head=[d["diameter"],d["head"],d["height"]])
    return p


def current(p):
    if p["mode"]=="component":
        return p["sketch"]
    if p["mode"]=="fastener":
        d,h,k = p["head"]
        return spec("Headed pin",dict(diameter=d,length=p["parameter"],head=h,height=k),p["density"])
    raise ValueError("Select a library component.")


def gear_loop(d):
    n,m = d["teeth"],d["module"]
    a.require(n*m<=500,"Pitch diameter exceeds 500 mm.")
    root = m*(n/2-1.25)
    a.require(d["bore"]/2 < root*.97,"Reduce bore or increase pitch diameter.")
    angle = (np.arange(n)[:,None]+np.array([-.39,-.16,.16,.39]))*2*np.pi/n
    radius = np.array([root,m*(n/2+1),m*(n/2+1),root])
    return np.stack((radius*np.cos(angle),radius*np.sin(angle)),axis=-1).reshape(-1,2)


def gear(d):
    xy = gear_loop(d)
    inner = xy/np.linalg.norm(xy,axis=1)[:,None]*(d["bore"]/2)
    def ring(q,z):
        return np.column_stack((q,np.full(len(q),z)))
    path = [ring(xy,0),ring(xy,d["width"]),ring(inner,d["width"]),ring(inner,0)]
    faces = []
    for u,v in zip(path,path[1:]+path[:1]):
        b,c = np.roll(u,-1,axis=0),np.roll(v,-1,axis=0)
        faces.extend([np.stack((u,b,c),axis=1),np.stack((u,c,v),axis=1)])
    return solids.Solid(np.concatenate(faces))


def spring(d):
    r,w,h,n = d["mean"]/2,d["wire"]/2,d["pitch"],d["turns"]
    a.require(r>=2*w and h>=2.2*w and h*n<=1000,
              "Mean diameter ≥ twice wire, pitch ≥ 1.1 × wire and rise ≤ 1000 mm.")
    t = np.linspace(0,2*np.pi*n,32*n+1)
    center = np.column_stack((r*np.cos(t),r*np.sin(t),t*h/(2*np.pi)))
    u = np.column_stack((np.cos(t),np.sin(t),np.zeros_like(t)))
    tangent = np.column_stack((-r*np.sin(t),r*np.cos(t),np.full_like(t,h/(2*np.pi))))
    v = np.cross(tangent,u)/np.linalg.norm(tangent,axis=1)[:,None]
    phi = np.arange(12)*2*np.pi/12
    rings = center[:,None,:]+w*(u[:,None,:]*np.cos(phi)[None,:,None]+v[:,None,:]*np.sin(phi)[None,:,None])
    b = np.roll(rings,-1,axis=1)
    faces = []
    for tri in ((rings[:-1],b[:-1],b[1:]),(rings[:-1],b[1:],rings[1:])):
        faces.append(np.stack(tri,axis=2).reshape(-1,3,3))
    for i in (0,-1):
        cap = np.stack((np.repeat(center[i:i+1] if i==0 else center[-1:],12,axis=0),rings[i],b[i]),axis=1)
        faces.append(cap[:,::-1] if i==0 else cap)
    return solids.Solid(np.concatenate(faces))


def mesh(s):
    a.require(isinstance(s,dict) and set(s)=={"schema","kind","values","density"} and s["schema"]==FORMAT)
    k,d = s["kind"],s["values"]
    spec(k,d,s["density"])
    if k=="Headed pin":
        from .mechanics import fastener_mesh
        return fastener_mesh(part(s))
    if k=="Spur gear":
        return gear(d)
    if k=="Spring":
        return spring(d)
    if k=="Chain plate":
        p,w,r = d["pitch"],d["width"],d["bore"]/2
        return solids.extrude(("Rounded",0,0,p+w,w,w/2),d["thickness"],
                              [("Circle",x,w/2,x+r,w/2) for x in (w/2,w/2+p)])
    if k=="Shaft":
        lo,hi,h = 0,d["diameter"]/2,d["length"]
    else:
        lo,hi,h = d["bore"]/2,d["outside"]/2,d["width"]
    a.require(hi-lo>=.01,"Outside diameter must exceed bore.")
    path = [(lo,0),(hi,0),(hi,h),(lo,h)]
    if k=="Bearing":
        b,c = lo+.22*(hi-lo),hi-.22*(hi-lo)
        path = [(lo,0),(b,0),(b,.1*h),(c,.1*h),(c,0),(hi,0),
                (hi,h),(c,h),(c,.9*h),(b,.9*h),(b,h),(lo,h)]
    if k=="Flanged bush":
        f,z = d["flange"]/2,h-d["lip"]
        a.require(f>hi and z>0,"Check flange diameter and lip thickness.")
        path = [(lo,0),(hi,0),(hi,z),(f,z),(f,h),(lo,h)]
    if k=="Pulley":
        g = hi-d["groove"]
        a.require(g>lo,"Groove intersects the bore.")
        path = [(lo,0),(hi,0),(hi,h*.15),(g,h*.45),(g,h*.55),(hi,h*.85),(hi,h),(lo,h)]
    return solids.turn_path(np.array(path,float))


def axes(s):
    d = s["values"]
    if s["kind"]=="Spur gear":
        loop = gear_loop(d)
        return [(*(-(loop.min(0)+loop.max(0))/2),d["bore"])]
    if s["kind"]=="Chain plate":
        return [(x,0,d["bore"]) for x in (-d["pitch"]/2,d["pitch"]/2)]
    return [(0,0,d["bore"])] if "bore" in d else []
