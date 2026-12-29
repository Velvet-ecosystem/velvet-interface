# SPDX-License-Identifier: GPL-3.0-only
"""C58 closed profile solids in millimetres. No device or slicer operations."""
from math import hypot, pi
import struct
import numpy as np

CIRCLES = ("Circle", "Concentric", "Tangent")
OUTLINES = (*CIRCLES, "Band", "Square", "Rectangle", "Rounded")
CUTS = (*CIRCLES, "Bolt circle")


def circle(x, y, r, n):
    angles = np.arange(n)*2*pi/n
    return np.stack((x+r*np.cos(angles), y+r*np.sin(angles)), axis=1)


def profile(row, n):
    kind,x,y,u,v = row[:5]
    if kind in CIRCLES or kind == "Band":
        return circle(x,y,hypot(u-x,v-y),n)
    if kind not in OUTLINES:
        raise ValueError("Select a closed profile.")
    left,right = sorted((x,u))
    bottom,top = sorted((y,v))
    if kind != "Rounded":
        return np.array([[left,bottom],[right,bottom],[right,top],[left,top]],float)
    r = row[5]
    pts = []
    for i,(a,b) in enumerate(((right-r,top-r),(left+r,top-r),
                               (left+r,bottom+r),(right-r,bottom+r))):
        for theta in np.linspace(i*pi/2,(i+1)*pi/2,n//4+1):
            pts.append([a+r*np.cos(theta),b+r*np.sin(theta)])
    pts = np.asarray(pts)
    return pts[np.linalg.norm(pts-np.roll(pts,1,axis=0),axis=1)>1e-8]


def holes(rows):
    for row in rows:
        kind,x,y,u,v = row[:5]
        if kind in CIRCLES:
            yield x,y,hypot(u-x,v-y)
        elif kind == "Bolt circle":
            pitch,d,n,angle = row[7:]
            for t in np.arange(n)*2*pi/n + angle*pi/180:
                yield x+pitch*np.cos(t)/2, y+pitch*np.sin(t)/2, d/2
        else:
            raise ValueError("Only circles and bolt patterns can cut holes.")


def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


class Solid:
    def __init__(self, triangles):
        # Validate the actual float32 vertices that the STL reader receives.
        tri = np.asarray(triangles, dtype="<f4").astype(float)
        if not np.isfinite(tri).all() or len(tri)==0:
            raise ValueError("No valid solid.")
        tri -= tri.min(axis=(0,1))
        tri = tri.astype("<f4").astype(float)
        a,b,c = tri.transpose(1,0,2)
        normals = np.cross(b-a,c-a)
        lengths = np.linalg.norm(normals,axis=1)
        if np.min(lengths) <= 1e-12:
            raise ValueError("A face collapsed at STL precision.")
        _, ids = np.unique(tri.reshape(-1,3),axis=0,return_inverse=True)
        ids = ids.reshape(-1,3)
        edges = np.column_stack((ids.ravel(),np.roll(ids,-1,axis=1).ravel()))
        edges = edges[:,0]*np.int64(ids.max()+1)+edges[:,1]
        reversed_edges = (edges%(ids.max()+1))*(ids.max()+1)+edges//(ids.max()+1)
        if len(np.unique(edges)) != len(edges) or not np.array_equal(np.sort(edges),np.sort(reversed_edges)):
            raise ValueError("Open or overlapping faces. Increase clearance or simplify the profile.")
        self.volume = float(np.einsum("ij,ij->",a,normals)/6)
        if self.volume <= 0:
            raise ValueError("Invalid solid orientation.")
        self.triangles = tri
        self.normals = normals/lengths[:,None]
        self.size = tri.max(axis=(0,1))

    def mass(self, density):
        if not 0 < density <= 100:
            raise ValueError("Density must be in g/cm³.")
        return self.volume*density/1000

    def stl(self):
        data = np.zeros(len(self.triangles), dtype=[("normal","<f4",3),("vertices","<f4",(3,3)),("attr","<u2")])
        data["normal"],data["vertices"] = self.normals,self.triangles
        return struct.pack("<80sI",b"Eleanor C58 | units mm",len(data))+data.tobytes()


def extrude(row, depth, cuts=()):
    from scipy.spatial import Delaunay, QhullError
    if not 0.001 <= depth <= 2000:
        raise ValueError("Depth must be 0.001–2000 mm.")
    outer = profile(row,160)
    rings = [outer]
    bores = list(holes(cuts))
    if row[0] == "Band":
        bores.insert(0,(row[1],row[2],row[7]/2))
    if len(bores)>128:
        raise ValueError("Maximum 128 holes per solid.")
    delta = np.roll(outer,-1,axis=0)-outer
    for i,(x,y,r) in enumerate(bores):
        margins = cross2(delta,np.array([x,y])-outer)/np.linalg.norm(delta,axis=1)
        if margins.min() <= r+1e-6:
            raise ValueError("Each hole needs clearance inside the profile.")
        if any(hypot(x-a,y-b)<=r+s+1e-6 for a,b,s in bores[:i]):
            raise ValueError("Holes cannot touch or overlap.")
        rings.append(circle(x,y,r,160 if r>=8 else 80)[::-1])
    xy = np.concatenate(rings)
    try:
        cap = Delaunay(xy).simplices
    except QhullError as exc:
        raise ValueError("Unable to triangulate this face.") from exc
    # Remove triangles entirely inside each circular opening. A missing
    # boundary segment will fail the oriented edge check in Solid.
    groups = np.repeat(np.arange(len(rings)),[len(r) for r in rings])[cap]
    cap = cap[(groups[:,0]==0) | np.any(groups != groups[:,:1],axis=1)]
    verts = np.vstack([np.column_stack((xy,np.full(len(xy),z))) for z in (0,depth)])
    n = len(xy)
    faces = [cap[:,::-1], cap+n]
    offset = 0
    for ring in rings:
        a = offset + np.arange(len(ring))
        b = np.roll(a,-1)
        faces.extend((np.column_stack((a,b,b+n)),np.column_stack((a,b+n,a+n))))
        offset += len(ring)
    return Solid(verts[np.concatenate(faces)])


def revolve(row, axis):
    if row[0] == "Band":
        raise ValueError("Extrude the band or revolve its rectangular section.")
    path = profile(row,80)
    radii = path[:,0]-axis
    if not np.isfinite(axis) or not 0 <= axis <= 2000 or radii.min() < 0:
        raise ValueError("Choose a vertical axis at or left of the profile.")
    if radii.min()==0 and row[0] not in ("Rectangle","Square"):
        raise ValueError("Leave clearance between the curved profile and the axis.")
    return turn_path(np.column_stack((radii,path[:,1])))


def turn_path(path):
    radii = path[:,0]
    theta = np.arange(128)*2*pi/128
    x = radii[:,None]*np.cos(theta)
    y = radii[:,None]*np.sin(theta)
    a = np.stack((x,y,np.broadcast_to(path[:,1,None],x.shape)),axis=2)
    b = np.roll(a,-1,axis=0)
    c,d = np.roll(b,-1,axis=1),np.roll(a,-1,axis=1)
    triangles = np.concatenate([np.stack(t,axis=2).reshape(-1,3,3) for t in ((a,d,c),(a,c,b))])
    keep = np.all(np.any(triangles!=np.roll(triangles,1,axis=1),axis=2),axis=1)
    return Solid(triangles[keep])
