# SPDX-License-Identifier: GPL-3.0-only
"""Versioned assembly recipes. Only declarative geometry enters the builder."""
import json
from types import SimpleNamespace
import numpy as np
from velvet_interface import drawing, solids

FILE = "Eleanor.assembly.json"
SCHEMA = "eleanor.assembly.11"
LIMIT = 12
MAX_BYTES = 1024*1024


def require(ok, message="Invalid assembly recipe."):
    if not ok:
        raise ValueError(message)


def number(n, low, high):
    return type(n) in (float,int) and low <= n <= high


def recipe(name, rows, profile=0, cuts=(), mode="extrude", parameter=8,
           density=10.36, position=(0,0,0)):
    return dict(name=name, sketch=json.loads(drawing.dump(rows)), profile=profile,
                cuts=list(cuts), mode=mode, parameter=parameter,
                density=density, position=list(position))


def sketch(part):
    return drawing.load(json.dumps(part["sketch"],allow_nan=False).encode())


def rebuild(part):
    require(isinstance(part,dict) and set(part)-{"yaw","mate","head","motion"}==set(
        "name sketch profile cuts mode parameter density position".split()))
    name = part["name"]
    require(isinstance(name,str) and name.isprintable() and name.strip() and len(name)<=40,
            "Name each component with 1–40 printable characters.")
    require(number(part["density"],.001,100))
    xyz = part["position"]
    require(isinstance(xyz,list) and len(xyz)==3 and all(number(v,-5000,5000) for v in xyz))
    require(number(part.get("yaw",0),-360,360))
    if part["mode"]=="fastener":
        from .mechanics import fastener_mesh
        return fastener_mesh(part)
    require("head" not in part)
    if part["mode"]=="component":
        from .components import mesh
        require(part["cuts"]==[] and part["parameter"]==0 and part["profile"]==0)
        spec = part["sketch"]
        require(isinstance(spec,dict) and spec.get("kind")!="Headed pin" and spec.get("density")==part["density"])
        return mesh(spec)
    rows = sketch(part)
    i, cuts, mode, p = (part[k] for k in ("profile","cuts","mode","parameter"))
    require(isinstance(cuts,list) and len(cuts)<=100)
    require(all(type(n) is int and 0<=n<len(rows) for n in [i]+cuts))
    require(len(set(cuts))==len(cuts) and i not in cuts and number(p,0,2000))
    require(rows[i][0] in solids.OUTLINES)
    if mode=="extrude":
        return solids.extrude(rows[i],p,[rows[j] for j in cuts])
    require(mode=="revolve" and not cuts)
    return solids.revolve(rows[i],p)


def encode(parts):
    raw = json.dumps(dict(schema=SCHEMA,parts=parts),allow_nan=False,
                     separators=(",",":")).encode()
    require(len(raw)<=MAX_BYTES, "Assembly exceeds 1 MiB.")
    return raw


def decode(raw):
    require(len(raw)<=MAX_BYTES)
    try:
        doc = json.loads(raw.decode("utf8"))
        require(isinstance(doc,dict) and set(doc)=={"schema","parts"} and doc["schema"] in ("eleanor.assembly.1","eleanor.assembly.2","eleanor.assembly.3","eleanor.assembly.4","eleanor.assembly.5","eleanor.assembly.6","eleanor.assembly.7","eleanor.assembly.8","eleanor.assembly.9","eleanor.assembly.10",SCHEMA))
        parts = doc["parts"]
        require(isinstance(parts,list) and len(parts)<=LIMIT)
        meshes = []
        for part in parts:
            meshes.append(rebuild(part))
            require(sum(len(m.triangles) for m in meshes)<=120000,
                    "Assembly exceeds the 120,000 triangle limit.")
        require(len({p["name"].casefold() for p in parts})==len(parts),
                "Give each component a different name.")
        from .mechanics import resolve
        resolve(parts,meshes)
        from .motion import saved
        saved(parts)
        return parts,meshes
    except (TypeError, IndexError, KeyError, RecursionError, OverflowError) as exc:
        raise ValueError("Malformed assembly data.") from exc


def compose(parts, meshes, gap=0):
    """Position local minima. Explode in list order, keeping the XY placement."""
    require(len(parts)==len(meshes)>0)
    from .mechanics import rotation, placements
    chunks,normals = [],[]
    for part,mesh,offset in zip(parts,meshes,placements(parts,meshes,gap)):
        rot = rotation(part)
        centre = mesh.size/2
        chunks.append((mesh.triangles-centre)@rot+centre+offset)
        normals.append(mesh.normals@rot)
    tri = np.concatenate(chunks)
    tri -= tri.min(axis=(0,1))
    return SimpleNamespace(triangles=tri,normals=np.concatenate(normals),
                           size=tri.max(axis=(0,1)),
                           volume=sum(m.volume for m in meshes),
                           grams=sum(m.mass(p["density"]) for p,m in zip(parts,meshes)))


def section(mesh, z):
    """Intersect with a horizontal plane using half-open triangle edges."""
    require(0 < z < mesh.size[2], "Choose a height strictly inside the part.")
    a = mesh.triangles
    b = np.roll(a,-1,axis=1)
    crossing = (a[:,:,2] > z) != (b[:,:,2] > z)
    start,end = a[crossing],b[crossing]
    t = (z-start[:,2])/(end[:,2]-start[:,2])
    segments = (start[:,:2]+t[:,None]*(end-start)[:,:2]).reshape(-1,2,2)
    return segments[np.linalg.norm(segments[:,0]-segments[:,1],axis=1)>1e-10]


def spans(segments, y):
    """Intervals of solid along +X at the requested local Y."""
    a,b = segments[:,0],segments[:,1]
    crossing = (a[:,1]>y)!=(b[:,1]>y)
    a,b = a[crossing],b[crossing]
    x = np.sort(a[:,0]+(y-a[:,1])*(b[:,0]-a[:,0])/(b[:,1]-a[:,1]))
    require(len(x)%2==0, "Probe crosses a vertex. Shift the probe slightly.")
    result = []
    for left,right in x.reshape(-1,2):
        if right-left>1e-7:
            if result and left-result[-1][1]<1e-7:
                result[-1] = (result[-1][0],right)
            else:
                result.append((left,right))
    return result
