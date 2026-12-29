# SPDX-License-Identifier: GPL-3.0-only
"""A small 2D sketch format. Coordinates are Cartesian millimetres."""
import json
import math

FORMAT = "eleanor.sketch.1"
TOOLS = ("Line", "Horizontal", "Vertical", "Rectangle", "Square", "Circle", "Measure", "Arc", "Rounded", "Centre line", "Construction", "Spacing")
WIDTH, HEIGHT = 160, 100
LIMIT = 100


class Sheet(list):
    def __init__(self, items=(), width=WIDTH, height=HEIGHT):
        if not all(type(n) is int and 20 <= n <= 2000 for n in (width, height)):
            raise ValueError("Sheet sides must be 20–2000 whole mm.")
        super().__init__(items)
        self.width, self.height = width, height


def bounds(items):
    return getattr(items, "width", WIDTH), getattr(items, "height", HEIGHT)


def polar(x, y, r, angle):
    a = math.radians(angle)
    return x + r*math.cos(a), y + r*math.sin(a)


def arc(item):
    _, x, y, u, v, sweep = item
    return x, y, math.hypot(u-x, v-y), math.degrees(math.atan2(v-y, u-x)) % 360, sweep


def shape(kind, x, y, u, v, *extra, sheet=(WIDTH, HEIGHT)):
    width, height = sheet

    if kind not in TOOLS[:-1] or not all(type(n) in (int, float) and -2000 <= n <= 2000
                                    for n in (x, y, u, v)):
        raise ValueError("Invalid tool or coordinates.")
    x, y, u, v = (round(n, 3) for n in (x, y, u, v))
    if kind == "Horizontal":
        v = y
    if kind == "Vertical":
        u = x
    if kind == "Square":
        v = round(y + math.copysign(abs(u - x), v - y), 3)
    if (x, y) == (u, v) or (kind in ("Rectangle", "Square", "Rounded") and (x == u or y == v)):
        raise ValueError("Choose two distinct points and a nonzero size.")
    if kind in ("Rounded", "Arc"):
        if len(extra) != 1 or type(extra[0]) not in (int, float):
            raise ValueError("Supply one radius or sweep.")
        limit = 359.999 if kind == "Arc" else min(abs(u-x), abs(v-y))/2
        if not 0.001 <= extra[0] <= limit + 1e-9 or round(extra[0], 3) != extra[0]:
            raise ValueError("Check the corner radius or counterclockwise sweep.")
    elif extra:
        raise ValueError("Unexpected parameters.")
    if kind == "Arc":
        a,b,r,start,sweep = arc((kind,x,y,u,v,*extra))
        angles = [start,start+sweep] + [t for t in (0,90,180,270) if (t-start)%360 <= sweep]
        inside = (0 <= x <= width and 0 <= y <= height and
                  all(-1e-9 <= i <= width+1e-9 and -1e-9 <= j <= height+1e-9
                      for i,j in (polar(x,y,r,t) for t in angles)))
    elif kind == "Circle":
        r = math.hypot(u - x, v - y)
        inside = r <= min(x, y, width - x, height - y) + 1e-9
    else:
        inside = 0 <= min(x, u) <= max(x, u) <= width and 0 <= min(y, v) <= max(y, v) <= height
    if not inside:
        raise ValueError("Keep the shape inside the current sheet.")
    return (kind, x, y, u, v, *extra)


SPECIAL = ("Bolt circle", "Band", "Concentric", "Tangent")
LINKS = ("Concentric","Tangent")
DENSITIES = {"Sterling silver":10.36, "Fine silver":10.49, "Copper":8.96, "Custom":1.0}


def band(inside, wall, width, density):
    if not all(type(n) in (int,float) and 0 < n <= 2000 for n in (inside,wall,width,density)):
        raise ValueError("Use positive band dimensions and density.")
    volume = math.pi * wall * (inside + wall) * width
    return math.pi * inside, volume, volume * density / 1000


def feature(kind, args, earlier, sheet):
    if not all(type(n) in (int,float) and -4000 <= n <= 4000 for n in args):
        raise ValueError("Invalid feature values.")
    if kind == "Bolt circle":
        x,y,pitch,d,count,angle = args
        if (type(count) is not int or not 2 <= count <= 64 or d <= 0 or pitch <= 0
                or pitch*math.sin(math.pi/count) + 1e-10 < d):
            raise ValueError("Use 2–64 holes with no overlap on a positive pitch circle.")
        radius = (pitch+d)/2
    elif kind == "Band":
        x,y,d,wall,width,density = args
        band(d,wall,width,density)
        radius = d/2 + wall
    elif kind in LINKS:
        index,d,angle = args
        if (type(index) is not int or not 0 <= index < len(earlier)
                or earlier[index][0] not in ("Circle",*LINKS) or d <= 0):
            raise ValueError("Choose an earlier circle and a positive diameter.")
        _,x,y,u,v = earlier[index][:5]
        radius = d/2
        if kind == "Tangent":
            x,y = polar(x,y,math.hypot(u-x,v-y)+radius,angle)
    else:
        raise ValueError("Unknown feature.")
    if min(x,y,sheet[0]-x,sheet[1]-y)+1e-9 < radius:
        raise ValueError("Feature extends beyond the sheet.")
    return (kind,x,y,x+radius,y,*args)


def transform(items, index, operation, px, py, degrees=0):
    row = items[index]
    kind,x,y,u,v,*extra = row
    if kind in (*LINKS,"Spacing"):
        raise ValueError("Transform the parent or edit the constraint.")
    if operation not in ("Rotate","Mirror X","Mirror Y"):
        raise ValueError("Invalid transformation.")
    if kind in ("Rectangle","Rounded","Square") and operation=="Rotate" and degrees % 90:
        raise ValueError("Axis-aligned rectangles rotate by multiples of 90 degrees.")
    def point(a,b):
        if operation == "Mirror X":
            return a, 2*py-b
        if operation == "Mirror Y":
            return 2*px-a,b
        return polar(px,py,math.hypot(a-px,b-py),math.degrees(math.atan2(b-py,a-px))+degrees)
    if kind == "Arc" and operation != "Rotate":
        u,v = polar(x,y,math.hypot(u-x,v-y),arc(row)[3]+extra[0])
    a,b = point(x,y)
    c,d = point(u,v)
    out = list(items)
    if kind in ("Bolt circle","Band"):
        extra[:2] = [round(a,3),round(b,3)]
        if kind == "Bolt circle":
            angle = extra[-1]
            extra[-1] = ((angle+degrees) if operation=="Rotate" else
                         (0 if operation=="Mirror X" else 180)-angle) % 360
        out[index] = feature(kind,extra,items[:index],bounds(items))
    else:
        if kind in ("Vertical","Horizontal"):
            kind = "Vertical" if abs(a-c)<1e-8 else "Horizontal" if abs(b-d)<1e-8 else "Line"
        out[index] = shape(kind,a,b,c,d,*extra,sheet=bounds(items))
    return rebuild(out,bounds(items))


def anchor(item):
    k,x,y,u,v = item[:5]
    return (x,y) if k in ("Circle","Arc",*SPECIAL) else ((x+u)/2,(y+v)/2)


def rebuild(items, sheet):
    out = Sheet((), *sheet)
    if len(items) > LIMIT:
        raise ValueError("100 elements per sketch.")
    for row in items:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            raise ValueError("Invalid element.")
        if row[0] in SPECIAL:
            out.append(feature(row[0],row[5:],out,sheet))
        elif row[0] == "Spacing":
            i,j = row[5:]
            if i == j or not all(type(n) is int and 0 <= n < len(out) and
                                 out[n][0] not in ("Measure", "Spacing") for n in (i,j)):
                raise ValueError("Select two different earlier profiles or guides.")
            a,b = anchor(out[i]),anchor(out[j])
            out.append(("Spacing", *a, *b, i, j))
        else:
            item = shape(*row, sheet=sheet)
            if tuple(row) != item:
                raise ValueError("Invalid constraints.")
            out.append(item)
    return out


def remove(items, index):
    rows = []
    for n, item in enumerate(items):
        if index == n:
            continue
        if item[0] in LINKS:
            if item[5] == index:
                raise ValueError("Delete the linked circle first.")
            item = (*item[:5],item[5]-int(item[5]>index),*item[6:])
        if item[0] == "Spacing":
            if index in item[5:]:
                raise ValueError("Delete dependent spacing measurements first.")
            item = (*item[:5], *(i - int(i > index) for i in item[5:]))
        rows.append(item)
    return rebuild(rows, bounds(items))


def move(items, index, dx, dy):
    k,x,y,u,v,*extra = items[index]
    if k in ("Band","Bolt circle"):
        return translate(items,index,dx,dy)
    if k in ("Spacing",*LINKS):
        raise ValueError("Move a linked object instead.")
    rows = list(items)
    rows[index] = shape(k,x+dx,y+dy,u+dx,v+dy,*extra,sheet=bounds(items))
    return rebuild(rows,bounds(items))


def translate(items,index,dx,dy):
    row = items[index]
    out = list(items)
    out[index] = feature(row[0],(row[1]+dx,row[2]+dy,*row[7:]),items[:index],bounds(items))
    return rebuild(out,bounds(items))


def dump(items):
    return json.dumps({"format": "eleanor.sketch.3", "sheet": bounds(items), "units": "mm", "items": items},
                      allow_nan=False, indent=2).encode()


def load(raw):
    if len(raw) > 65536:
        raise ValueError("Drawing is too large.")
    try:
        doc = json.loads(raw.decode("utf8"))
        rows = doc["items"]
        if (doc["format"] not in (FORMAT,"eleanor.sketch.2","eleanor.sketch.3") or doc["units"] != "mm" or not isinstance(rows, list)
                or len(rows) > LIMIT):
            raise ValueError
        dims = [WIDTH, HEIGHT] if doc["format"] == FORMAT else doc["sheet"]
        if not isinstance(dims, list) or len(dims) != 2:
            raise ValueError
        return rebuild(rows, tuple(dims))
    except (KeyError, ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid or unsupported Eleanor drawing.") from exc


def num(value):
    return ("%.3f" % value).rstrip("0").rstrip(".")


def size(item):
    if item[0] == "Bolt circle":
        return "%d x D%s / PCD %s" % (item[9],num(item[8]),num(item[7]))
    if item[0] == "Band":
        return "ID %s / OD %s" % (num(item[7]),num(item[7]+2*item[8]))
    if item[0] in LINKS:
        return "D " + num(item[6])
    kind, x, y, u, v = item[:5]
    if kind == "Arc":
        return "R " + num(math.hypot(u-x,v-y)) + " / " + num(item[5]) + " deg"
    if kind in ("Rectangle", "Square", "Rounded"):
        return num(abs(u-x)) + " x " + num(abs(v-y)) + (" R" + num(item[5]) if kind == "Rounded" else "")
    distance = math.hypot(u-x, v-y)
    return "D " + num(2*distance) if kind == "Circle" else num(distance)


def primitives(item, sheet=(WIDTH,HEIGHT), context=()):
    """Common geometry for the canvas, SVG and DXF. D denotes diameter."""
    kind, x, y, u, v = item[:5]
    if kind in LINKS:
        yield from primitives(("Circle",x,y,u,v),sheet,context)
        return
    if kind in ("Bolt circle","Band"):
        if kind == "Bolt circle":
            pitch,d,n,angle = item[7:]
            yield "circle","GUIDES",(x,y,pitch/2)
            for i in range(n):
                a,b = polar(x,y,pitch/2,angle+360*i/n)
                yield "circle","PROFILE",(a,b,d/2)
        else:
            yield "circle","PROFILE",(x,y,item[7]/2)
            yield "circle","PROFILE",(x,y,u-x)
        text = size(item)+" mm"
        yield "text","DIMENSIONS",(max(0,x-.8*len(text)),min(sheet[1]-3,y+u-x+2),text)
        return
    if kind in ("Centre line","Construction"):
        yield "line", "CENTRE" if kind == "Centre line" else "GUIDES", (x,y,u,v)
        return
    if kind == "Arc":
        data = arc(item)
        yield "arc", "PROFILE", data
        tx,ty = polar(x,y,data[2]+3,data[3]+data[4]/2)
    elif kind == "Rounded":
        l,h = sorted((x,u))
        b,t = sorted((y,v))
        r = item[5]
        for line in ((l+r,b,h-r,b),(h,b+r,h,t-r),(h-r,t,l+r,t),(l,t-r,l,b+r)):
            if math.hypot(line[0]-line[2],line[1]-line[3]) > 1e-8:
                yield "line", "PROFILE", line
        for a,c,start in ((h-r,t-r,0),(l+r,t-r,90),(l+r,b+r,180),(h-r,b+r,270)):
            yield "arc", "PROFILE", (a,c,r,start,90)
        tx,ty = (l+h)/2,t+2
    elif kind == "Circle":
        r = math.hypot(u-x, v-y)
        yield "circle", "PROFILE", (x, y, r)
        yield "line", "DIMENSIONS", (x-r, y, x+r, y)
        radii = sorted({math.hypot(t[3]-x,t[4]-y) for t in context
                        if t[0] in ("Circle",*LINKS) and t[1:3] == (x,y)})
        rank = radii.index(r) if r in radii else 0
        if len(radii) > 1:
            tx,ty = x, y + (3+5*(rank//2)) * (-1 if rank%2 else 1) - (2 if rank%2 else 0)
        else:
            tx,ty = x, y + 3
    elif kind in ("Rectangle", "Square", "Rounded"):
        for line in ((x,y,u,y), (u,y,u,v), (u,v,x,v), (x,v,x,y)):
            yield "line", "PROFILE", line
        tx, ty = (x+u)/2, max(y,v) + 2
    else:
        layer = "DIMENSIONS" if kind in ("Measure","Spacing") else "PROFILE"
        yield "line", layer, (x,y,u,v)
        tx, ty = (x+u)/2, (y+v)/2 + 2
        if kind in ("Measure","Spacing"):
            for a,b in ((x,y), (u,v)):
                yield "line", layer, (a-1,b-1,a+1,b+1)
    text = size(item) + (" mm" if kind != "Arc" else "")
    yield "text", "DIMENSIONS", (max(1, min(sheet[0] - 1.65*len(text), tx - .8*len(text))),
                                  max(1,min(sheet[1]-3, ty)), text)


def svg(items):
    width,height = bounds(items)
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width+4}mm" height="{height+4}mm" viewBox="-2 -2 {width+4} {height+4}">']
    for item in items:
        for tag, layer, values in primitives(item, bounds(items), items):
            colour = "#16374a" if layer == "PROFILE" else "#a44428"
            if tag == "text":
                x,y,t = values
                lines.append(f'<text x="{x}" y="{height-y}" font-size="2.5" font-family="monospace" fill="{colour}">{t}</text>')
                continue
            if tag == "arc":
                x,y,r,a,sweep = values
                i,j = polar(x,y,r,a)
                u,v = polar(x,y,r,a+sweep)
                attrs = f'd="M {i} {height-j} A {r} {r} 0 {int(sweep>180)} 0 {u} {height-v}"'
                tag = "path"
            elif tag == "line":
                x,y,u,v = values
                attrs = f'x1="{x}" y1="{height-y}" x2="{u}" y2="{height-v}"'
            else:
                x,y,r = values
                attrs = f'cx="{x}" cy="{height-y}" r="{r}"'
            if layer in ("CENTRE","GUIDES"):
                colour = "#497c98"
                attrs += ' stroke-dasharray="5 1 1 1"' if layer == "CENTRE" else ' stroke-dasharray="2 1"'
            lines.append(f'<{tag} {attrs} stroke="{colour}" fill="none" stroke-width="0.28"/>')
    return ("\n".join(lines) + "\n</svg>\n").encode()


def dxf(items):
    """ASCII DXF, one drawing unit per mm. Dimensions are separate annotations."""
    out = []

    def emit(*args):
        out.extend(map(str, args))

    emit(0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1009",9,"$MEASUREMENT",70,1,
         9,"$INSUNITS",70,4,0,"ENDSEC",0,"SECTION",2,"TABLES",0,"TABLE",2,"LAYER",70,5)
    for layer, colour in (("0",7), ("PROFILE",7), ("DIMENSIONS",1),("GUIDES",4),("CENTRE",5)):
        emit(0,"LAYER",2,layer,70,0,62,colour,6,"CONTINUOUS")
    emit(0,"ENDTAB",0,"ENDSEC",0,"SECTION",2,"ENTITIES")
    for item in items:
        for tag, layer, vals in primitives(item, bounds(items), items):
            emit(0,tag.upper(),8,layer,10,vals[0],20,vals[1],30,0)
            if tag == "line":
                emit(11,vals[2],21,vals[3],31,0)
            elif tag == "arc":
                emit(40,vals[2],50,vals[3],51,(vals[3]+vals[4])%360)
            elif tag == "circle":
                emit(40,vals[2])
            else:
                emit(40,2.5,1,vals[2])
    emit(0,"ENDSEC",0,"EOF")
    return ("\r\n".join(out) + "\r\n").encode("ascii")


def hit(items, x, y, tolerance, hidden=()):
    """Pick the closest edge, giving the newest object priority on ties."""
    best, selected = tolerance, None
    for index, item in enumerate(items):
        for tag, layer, data in primitives(item, bounds(items), items):
            if layer in hidden or tag == "text" or (layer == "DIMENSIONS" and item[0] == "Circle"):
                continue
            a,b = data[:2]
            if tag == "line":
                dx,dy = data[2]-a,data[3]-b
                t = min(1,max(0,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy or 1)))
                distance = math.hypot(x-a-t*dx,y-b-t*dy)
            else:
                distance = abs(math.hypot(x-a,y-b)-data[2])
                if tag == "arc" and (math.degrees(math.atan2(y-b,x-a))-data[3])%360 > data[4]:
                    distance = min(math.hypot(x-i,y-j) for i,j in
                                   (polar(a,b,data[2],angle) for angle in (data[3],data[3]+data[4])))
            if layer == "DIMENSIONS":
                distance += tolerance * .1
            if distance <= best:
                best, selected = distance, index
    return selected


def template(name):
    if name == "Mechanical":
        return rebuild([
            ("Rounded",20,30,160,90,10),
            ("Circle",45,60,55,60), ("Circle",135,60,145,60),
            ("Centre line",10,60,170,60),
            ("Centre line",45,22,45,60), ("Centre line",135,22,135,60),
            ("Spacing",0,0,0,0,1,2),
        ], (180,120))
    if name == "Jewellery":
        return rebuild([
            ("Circle",32,35,42,35), ("Circle",32,35,46,35),
            ("Centre line",12,35,52,35), ("Construction",15,12,49,12),
            ("Rounded",67,25,97,45,4),
            ("Construction",82,18,82,45),
            ("Arc",82,45,94,45,180),
        ], (112,70))
    raise ValueError("Unknown template.")
