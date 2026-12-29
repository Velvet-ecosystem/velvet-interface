# SPDX-License-Identifier: GPL-3.0-only
"""Axial assemblies. Coordinates and clearances are in mm."""
import csv
import io
import math
import itertools
import numpy as np
from . import assembly as a, solids


def rotation(part):
    angle = math.radians(part.get("yaw",0))
    c,s = math.cos(angle),math.sin(angle)
    return np.array([[c,s,0],[-s,c,0],[0,0,1]])


def fastener_mesh(part):
    a.require(isinstance(part.get("head"),list) and len(part["head"])==3)
    d,h,k = part["head"]
    length = part["parameter"]
    a.require(all(a.number(v,.01,2000) for v in (d,h,k,length)) and h>d,
              "Use positive dimensions and a head wider than the shank.")
    a.require(part["sketch"] is None and part["cuts"]==[] and part["profile"]==0)
    return solids.turn_path(np.array([[0,0],[d/2,0],[d/2,length],
                                     [h/2,length],[h/2,length+k],[0,length+k]],float))


def row_of(part):
    return a.sketch(part)[part["profile"]]


def bores(part,mesh):
    """World axis positions, nominal diameter, in stable cut order."""
    centre = mesh.size[:2]/2
    pos = np.asarray(part["position"][:2],float)+centre
    if part["mode"]=="fastener":
        return []
    if part["mode"]=="component":
        from .components import axes
        return [(*(np.array([x,y])@rotation(part)[:2,:2]+pos),d) for x,y,d in axes(part["sketch"])]
    row = row_of(part)
    if part["mode"]=="revolve":
        r = float(solids.profile(row,80)[:,0].min()-part["parameter"])
        return [(*pos,2*r)] if r>0 else []
    rows = a.sketch(part)
    raw = list(solids.holes([rows[i] for i in part["cuts"]]))
    if row[0]=="Band":
        raw.insert(0,(row[1],row[2],row[7]/2))
    outline = solids.profile(row,160)
    mid = (outline.min(0)+outline.max(0))/2
    return [(*((np.array([x,y])-mid)@rotation(part)[:2,:2]+pos),2*r) for x,y,r in raw]


def shaft(part,mesh):
    if part["mode"]=="fastener":
        return part["head"][0]
    if part["mode"]=="component":
        s = part["sketch"]
        a.require(s["kind"] in ("Bearing","Shaft","Spacer","Washer","Flanged bush"),
                  "Choose a cylindrical part or centre alignment.")
        return s["values"].get("diameter",s["values"].get("outside"))
    if part["mode"]=="revolve" or row_of(part)[0] in (*solids.CIRCLES,"Band"):
        return float(mesh.size[0])
    raise ValueError("Choose a round component as the shaft.")


def resolve(parts,meshes,preview=False):
    for i,p in enumerate(parts):
        if "mate" not in p:
            continue
        mate = p["mate"]
        a.require(isinstance(mate,list) and len(mate)==3)
        j,k,dz = mate
        a.require(type(j) is int and 0<=j<i and type(k) is int and a.number(dz,-5000,5000),
                  "An alignment needs an earlier parent and a valid offset.")
        parent = parts[j]
        pos = np.asarray(parent["position"],float)
        centre = pos[:2]+meshes[j].size[:2]/2
        z = pos[2]+dz
        if k!=-1:
            options = bores(parent,meshes[j])
            a.require(0<=k<len(options),"Linked bore is missing. Detach the child before removing that bore.")
            centre = np.asarray(options[k][:2])
            shaft(p,meshes[i])
            if p["mode"]=="fastener":
                z += meshes[j].size[2]-p["parameter"]
        p["position"] = [*map(float,centre-meshes[i].size[:2]/2),float(z)]
        a.require(preview or all(abs(x)<=5000 for x in p["position"]),"Aligned position outside the workspace.")


def clearance(parts,meshes,i):
    p = parts[i]
    if "mate" not in p or p["mate"][1]<0:
        return None
    j,k,_ = p["mate"]
    return bores(parts[j],meshes[j])[k][2]-shaft(p,meshes[i])


def add_fasteners(parts,meshes,j,indices,diameter,length,head,height,density):
    holes = bores(parts[j],meshes[j])
    a.require(indices and len(set(indices))==len(indices) and len(parts)+len(indices)<=a.LIMIT,
              "Choose distinct holes within the 12-part limit.")
    out = parts[:]
    occupied = {tuple(p["mate"][:2]) for p in parts if p["mode"]=="fastener" and "mate" in p}
    for k in indices:
        a.require(0<=k<len(holes) and (j,k) not in occupied,"A chosen hole is missing or occupied.")
        a.require(diameter<=holes[k][2]<head,"Shank must fit and head must span the bore.")
        out.append(dict(name="Pin %02d-%02d"%(j+1,k+1),sketch=None,profile=0,cuts=[],
                        mode="fastener",parameter=length,density=density,head=[diameter,head,height],
                        position=[0,0,0],mate=[j,k,0]))
    return a.decode(a.encode(out))


def placements(parts,meshes,gap):
    if not gap:
        return [np.asarray(p["position"],float) for p in parts]
    result = []
    z = 0.
    for p,m in zip(parts,meshes):
        if p["mode"]!="fastener":
            result.append(np.array([*p["position"][:2],z]))
            z += m.size[2]+gap
        else:
            result.append(None)
    for i,offset in enumerate(result):
        if offset is None:
            result[i] = np.array([*parts[i]["position"][:2],z])
    return result


def _polygon(loops):
    try:
        from osgeo import ogr
    except ImportError:
        raise ImportError("Pair checks require GDAL with the Python osgeo bindings and GEOS.")
    a.require(ogr.GetGEOSVersionMajor()>0,"GDAL requires GEOS.")
    poly = ogr.Geometry(ogr.wkbPolygon)
    for coords in loops:
        ring = ogr.Geometry(ogr.wkbLinearRing)
        for x,y in coords:
            ring.AddPoint_2D(float(x),float(y))
        ring.CloseRings()
        poly.AddGeometry(ring)
    a.require(poly.IsValid(),"Invalid check geometry.")
    return poly


def slabs(p,m):
    """Constant cross sections for straight extrusions and cylindrical steps."""
    pos = np.array(p["position"],float)
    z = pos[2]
    x,y = pos[:2]+m.size[:2]/2
    if p["mode"]=="fastener":
        d,h,k = p["head"]
        mid = z+p["parameter"]
        return [(z,mid,_polygon([solids.circle(x,y,d/2,128)])),
                (mid,mid+k,_polygon([solids.circle(x,y,h/2,128)]))]
    if p["mode"]=="component":
        from .components import gear_loop
        s = p["sketch"]
        d,k = s["values"],s["kind"]
        if k in ("Spring","Pulley"):
            return None
        def ring(lo,hi,inner,outer):
            loops = [solids.circle(x,y,outer/2,128)]
            if inner:
                loops.append(solids.circle(x,y,inner/2,128)[::-1])
            return z+lo,z+hi,_polygon(loops)
        if k=="Shaft":
            return [ring(0,d["length"],0,d["diameter"])]
        if k in ("Chain plate","Spur gear"):
            if k=="Chain plate":
                w = d["width"]
                outer = solids.profile(("Rounded",0,0,d["pitch"]+w,w,w/2),160)

            else:
                outer = gear_loop(d)

            rot = rotation(p)[:2,:2]
            outer -= (outer.min(0)+outer.max(0))/2
            loops = [outer@rot+[x,y]]
            # Compare nominal bores with the same angular sampling as round shafts.
            loops.extend(solids.circle(i,j,dia/2,128)[::-1] for i,j,dia in bores(p,m))
            return [(z,z+m.size[2],_polygon(loops))]
        h,o,b = d["width"],d["outside"],d["bore"]
        if k=="Flanged bush":
            return [ring(0,h-d["lip"],b,o),ring(h-d["lip"],h,b,d["flange"])]
        if k=="Bearing":
            t = (o-b)*.22
            return [ring(.1*h,.9*h,b,o)]+[ring(lo,hi,i,j) for lo,hi in ((0,.1*h),(.9*h,h))
                                         for i,j in ((b,b+t),(o-t,o))]
        return [ring(0,h,b,o)]
    row = row_of(p)
    if p["mode"]=="revolve":
        if row[0] not in ("Rectangle","Square"):
            return None
        loops = [solids.circle(x,y,m.size[0]/2,128)]
        loops.extend(solids.circle(i,j,d/2,128)[::-1] for i,j,d in bores(p,m))
    else:
        outer = solids.profile(row,160)
        centre = (outer.min(0)+outer.max(0))/2
        rot = rotation(p)[:2,:2]
        loops = [(outer-centre)@rot+[x,y]]
        for i,j,d in bores(p,m):
            n = 160 if d>=16 or row[0]=="Band" and (i,j)==(x,y) else 80
            loops.append((solids.circle(0,0,d/2,n)@rot+[i,j])[::-1])
    return [(z,z+m.size[2],_polygon(loops))]


def compare(left,right):
    if left is None or right is None:
        return "Unchecked",None
    minimum = float("inf")
    for (az,at,pa),(bz,bt,pb) in itertools.product(left,right):
        overlap = min(at,bt)-max(az,bz)
        distance = pa.Distance(pb)
        a.require(distance>=0,"Geometry distance unavailable.")
        if overlap>1e-7 and distance<=1e-7:
            intersection = pa.Intersection(pb)
            a.require(intersection is not None,"Geometry intersection unavailable.")
            if intersection.GetDimension()==2 and intersection.GetArea()>1e-8:
                return "Interference",0.
        minimum = min(minimum,math.hypot(max(-overlap,0),distance))
    return ("Contact" if minimum<=1e-7 else "Gap"),minimum


def checks(parts,meshes):
    spans = [slabs(p,m) for p,m in zip(parts,meshes)]
    return [(i,j,*compare(spans[i],spans[j])) for i,j in itertools.combinations(range(len(parts)),2)]


def bom(parts,meshes):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Item","Component","Qty","Operation","X mm","Y mm","Z mm","Z rotation deg",
                     "Density g/cm3","Volume mm3","Mass g","Parent item","Bore","Diametral gap mm",
                     "Shank diameter mm","Shank length mm","Head diameter mm","Head height mm"])
    for i,(p,m) in enumerate(zip(parts,meshes)):
        name = p["name"]
        if name.lstrip().startswith(("=","+","-","@")):
            name = "'"+name
        mate = p.get("mate")
        gap = clearance(parts,meshes,i)
        pin = p.get("head")
        writer.writerow([i+1,name,1,p["mode"],*[round(v,5) for v in p["position"]],p.get("yaw",0),
                         p["density"],round(m.volume,4),round(m.mass(p["density"]),4),
                         mate[0]+1 if mate else "",mate[1]+1 if mate and mate[1]>=0 else "",
                         round(gap,5) if gap is not None else "",
                         *([pin[0],p["parameter"],pin[1],pin[2]] if pin else [""]*4)])
    return buf.getvalue().encode("utf-8-sig")
