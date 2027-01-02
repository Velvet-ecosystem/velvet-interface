# SPDX-License-Identifier: GPL-3.0-only
"""Portable labelled wiring graphs. No real device access or electrical simulation."""
import csv
import io
import json
import re
from .wearable_shelf import unique

FILE = "Eleanor.circuit.json"
SCHEMA = "eleanor.circuit.1"
LIMIT = 131072
W,H = 1000,600
# prefix, left and right terminal pairs, default annotation
TYPES = {
    "DC supply":("V",("-","+"),"12 V"),
    "Fuse":("F",("1","2"),"Fuse"),
    "Switch":("S",("1","2"),"Switch"),
    "Relay":("K",("A1","A2","COM","NO"),"Relay"),
    "Resistor":("R",("1","2"),"1 kΩ"),
    "Capacitor":("C",("1","2"),"100 nF"),
    "Diode":("D",("A","K"),"Diode"),
    "LED":("L",("A","K"),"LED"),
    "Connector":("J",("1","2"),"2 pin"),
    "Lamp":("H",("1","2"),"Lamp"),
}
CONTACTS = {"Relay","Switch"}


def require(ok,msg="Invalid circuit."):
    if not ok:
        raise ValueError(msg)


def blank():
    return dict(schema=SCHEMA,parts={},wires=[])


def component(kind,x,y,value=None,flip=False,closed=False):
    return dict(kind=kind,x=x,y=y,value=TYPES[kind][2] if value is None else value,
                flip=flip,closed=closed)


def terminals(p):
    pins=TYPES[p["kind"]][1]
    return {pin:(p["x"]+(-60 if i%2==0 else 60)*(-1 if p["flip"] else 1),
                 p["y"]+(0 if len(pins)==2 else -60 if i<2 else 60))
            for i,pin in enumerate(pins)}


def nodes(doc):
    return {ref+"."+pin:pt for ref,p in doc["parts"].items() for pin,pt in terminals(p).items()}


def validate(doc):
    require(type(doc) is dict and set(doc)=={"schema","parts","wires"} and doc["schema"]==SCHEMA)
    parts,wires=doc["parts"],doc["wires"]
    require(type(parts) is dict and len(parts)<=60,"Use at most 60 symbols.")
    require(type(wires) is list and len(wires)<=160,"Use at most 160 wires.")
    for name,p in parts.items():
        require(type(name) is str and re.fullmatch(r"[A-Z][A-Z0-9]{0,7}",name),"Invalid reference.")
        require(type(p) is dict and set(p)=={"kind","x","y","value","flip","closed"})
        k=p["kind"]
        require(type(k) is str and k in TYPES)
        require(type(p["flip"]) is bool and type(p["closed"]) is bool and (not p["closed"] or k in CONTACTS))
        require(type(p["value"]) is str and p["value"].isprintable() and 1<=len(p["value"])<=24)
        m=120 if k=="Relay" else 60
        require(type(p["x"]) is int and type(p["y"]) is int and 80<=p["x"]<=W-80
                and m<=p["y"]<=H-m,"Place the whole symbol on the sheet.")
    pins=nodes(doc)
    seen=set()
    for wire in wires:
        require(type(wire) is list and len(wire)==3)
        a,b,via=wire
        require(all(type(n) is str and n in pins for n in (a,b)),"Missing terminal.")
        pair=tuple(sorted((a,b)))
        require(a!=b and pair not in seen,"Choose two distinct pins without a duplicate wire.")
        seen.add(pair)
        require(type(via) is list and len(via)<=12,"Use at most 12 bends per wire.")
        for pt in via:
            require(type(pt) is list and len(pt)==2 and all(type(v) is int for v in pt)
                    and 0<=pt[0]<=W and 0<=pt[1]<=H)
    return doc


def encode(doc):
    raw=json.dumps(validate(doc),allow_nan=False,indent=1).encode()
    require(len(raw)<=LIMIT,"Sheet exceeds 128 KiB.")
    return raw


def decode(raw):
    require(len(raw)<=LIMIT,"Sheet exceeds 128 KiB.")
    try:
        return validate(json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique))
    except (RecursionError,TypeError,OverflowError,KeyError) as exc:
        raise ValueError("Malformed wiring data.") from exc


def read(path):
    with path.open("rb") as f:
        return decode(f.read(LIMIT+1))


def nets(doc,conducting=False):
    validate(doc)
    roots={n:n for n in nodes(doc)}
    def root(n):
        while n!=roots[n]:
            n=roots[n]
        return n
    def join(a,b):
        roots[root(a)]=root(b)
    for a,b,_ in doc["wires"]:
        join(a,b)
    if conducting:
        for ref,p in doc["parts"].items():
            if p["kind"]=="Fuse" or p["closed"]:
                a,b=TYPES[p["kind"]][1][-2:]
                join(ref+"."+a,ref+"."+b)
    groups={}
    for n in sorted(roots):
        groups.setdefault(root(n),[]).append(n)
    return list(groups.values())


def checks(doc):
    physical=nets(doc)
    live={n:i for i,g in enumerate(nets(doc,True)) for n in g}
    hits=[]
    sources=[]
    for ref,p in doc["parts"].items():
        pins=[ref+"."+n for n in terminals(p)]
        if p["kind"]=="DC supply":
            sources.append(ref)
            if live[pins[0]]==live[pins[1]]:
                hits.append(ref+" • supply pins joined by wires, fuse or closed contacts")
        elif p["kind"] not in ("Connector","Fuse","Switch") and live[pins[0]]==live[pins[1]]:
            hits.append(ref+" • "+("coil" if p["kind"]=="Relay" else "component")+" bypassed")
    if not sources:
        hits.append("No DC supply on sheet")
    hits.extend(g[0]+" • unconnected pin" for g in physical if len(g)==1)
    occupied={}
    for n,pt in nodes(doc).items():
        if pt in occupied:
            hits.append(n+" and "+occupied[pt]+" • overlapping terminals")
        occupied[pt]=n
    return hits


def table(doc,mode):
    buf=io.StringIO()
    writer=csv.writer(buf)
    groups=nets(doc)
    if mode=="BOM":
        writer.writerow(["Reference","Symbol","Annotation","Contact"])
        for ref,p in doc["parts"].items():
            value=p["value"]
            if value.lstrip().startswith(("=","+","-","@")):
                value="'"+value
            writer.writerow([ref,p["kind"],value,
                             ("closed" if p["closed"] else "open") if p["kind"] in CONTACTS else ""])
    elif mode=="Nets":
        writer.writerow(["Net","Reference","Pin"])
        for i,group in enumerate(groups,1):
            for n in group:
                writer.writerow(["N%02d"%i,*n.split(".")])
    else:
        require(mode=="Wires")
        writer.writerow(["Wire","From","To"])
        for i,(a,b,_) in enumerate(doc["wires"],1):
            writer.writerow(["W%02d"%i,a,b])
    return buf.getvalue().encode("utf-8-sig")


def example():
    d=blank()
    d["parts"]=dict(V1=component("DC supply",140,180),
                    F1=component("Fuse",360,180,"Inline"),
                    S1=component("Switch",580,180,"Command",closed=True),
                    K1=component("Relay",800,240,"Coil / NO",closed=True),
                    D1=component("Diode",800,70,"Flyback",flip=True),
                    H1=component("Lamp",580,460,"Indicator"),
                    J1=component("Connector",140,460,"Loopback"))
    d["wires"]=[
        ["V1.+","F1.1",[]],["F1.2","S1.1",[]],["S1.2","K1.A1",[]],
        ["K1.A1","D1.K",[[690,180],[690,70]]],["K1.A2","D1.A",[[920,180],[920,70]]],
        ["K1.A2","J1.1",[[950,180],[950,550],[40,550],[40,460]]],
        ["F1.2","K1.COM",[[460,180],[460,300]]],
        ["K1.NO","H1.2",[[900,300],[900,460]]],
        ["H1.1","J1.2",[]],["J1.1","V1.-",[[40,460],[40,180]]],["J1.1","J1.2",[[60,460],[60,380],[230,380],[230,460]]]]
    return validate(d)


def indicator():
    d=blank()
    d["parts"]=dict(V1=component("DC supply",150,150,"5 V"),
                    S1=component("Switch",380,150,"Enable",closed=True),
                    R1=component("Resistor",600,150,"1 kΩ"),
                    L1=component("LED",830,150,"Status"),
                    C1=component("Capacitor",600,420,"100 nF"))
    d["wires"]=[["V1.+","S1.1",[]],["S1.2","R1.1",[]],["R1.2","L1.A",[]],
                ["L1.K","C1.2",[[940,150],[940,420]]],
                ["S1.2","C1.1",[[480,150],[480,420]]],
                ["C1.2","V1.-",[[700,420],[700,520],[60,520],[60,150]]]]
    return validate(d)
