# SPDX-License-Identifier: GPL-3.0-only
"""Private owner-reviewed experiment records, independent of any one simulator."""
import json
import math
from datetime import datetime, timezone
from .private_wearables import Collection, check
from .wearable_shelf import unique
from .engineering_projects import CATEGORIES

SCHEMA = "eleanor.experiment.1"
LIMIT = 65536
DOMAINS = CATEGORIES + ("Controls","Materials","Other")
MAE = "post_step_mean_absolute_error_rpm"
MEAN = "final_second_mean_rpm"


def parse(raw):
    check(isinstance(raw,bytes) and len(raw)<=LIMIT,"Use a JSON file of at most 64 KiB.")
    try:
        doc = json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)
    except RecursionError as exc:
        raise ValueError("JSON nesting too deep.") from exc
    check(type(doc) is dict,"Expected a JSON object.")
    return doc


def read(path):
    check(path.is_file() and not path.is_symlink(),"Choose a regular file.")
    with path.open("rb") as f:
        return f.read(LIMIT+1)


def numeric(x,hi):
    return type(x) in (float,int) and 0<=x<=hi and math.isfinite(x)


def report(doc):
    from .motion import validate
    msg = "Expected an unmodified C68 governor report."
    check(type(doc) is dict and set(doc)=={"schema","model","motion","hz","load_step_seconds","full","governed"},msg)
    check(doc["schema"]=="eleanor.governor.1" and doc["model"]=="C68 ideal pressure interpolation"
          and doc["hz"]==1000 and doc["load_step_seconds"]==4,msg)
    cfg = doc["motion"]
    check(type(cfg) is dict and "governor" in cfg,msg)
    # Reports carry motion roles but no meshes. Check role constraints against
    # the maximum recipe size. Replay evaluates dynamics only.
    try:
        validate(cfg,[dict(mode="part") for _ in range(12)])
    except (TypeError,KeyError,OverflowError,IndexError,AttributeError) as exc:
        raise ValueError(msg) from exc
    for key in ("full","governed"):
        r = doc[key]
        check(type(r) is dict and set(r)=={"outcome","seconds","peak",MEAN,MAE},msg)
        check(r["outcome"] in ("Still turning","No start","Stalled","Study limit")
              and numeric(r["seconds"],8) and numeric(r["peak"],301),msg)
        if r["outcome"]=="Still turning":
            check(r["seconds"]==8 and numeric(r[MEAN],301) and numeric(r[MAE],301),msg)
        else:
            check(r[MEAN] is None and r[MAE] is None,msg)
    return doc


def replay(doc):
    from . import indicator, governor, flywheel
    cfg = report(doc)["motion"]
    study = indicator.Study(cfg)
    c = governor.Comparison(cfg,study,flywheel.run(study,cfg["flywheel"]))
    mismatches = []
    for key,rows in (("full",c.base),("governed",c.rows)):
        for field,value in c.metrics(rows).items():
            ref = doc[key][field]
            if ref==value:
                continue
            if type(value) in (int,float) and type(ref) in (int,float) and math.isclose(value,ref,abs_tol=1e-6,rel_tol=1e-6):
                continue
            mismatches.append(key+" / "+field)
    return mismatches


def record(domain,subject,conditions,result,lesson="",tags="",source=None):
    return dict(schema=SCHEMA,domain=domain,subject=subject,conditions=conditions,
                result=result,lesson=lesson,tags=tags,report=source,
                recorded=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def validate(raw):
    d = parse(raw)
    check(set(d)==set(record("","","","")) and d["schema"]==SCHEMA and d["domain"] in DOMAINS,
          "Unknown experiment format.")
    for k,limit in (("subject",300),("conditions",2000),("result",2000),("lesson",2000),
                    ("tags",160),("recorded",40)):
        v = d[k]
        check(type(v) is str and len(v)<=limit and all(c.isprintable() or c=="\n" for c in v),
              "Check length and characters in "+k)
        if k not in ("lesson","tags"):
            check(bool(v.strip()),"Enter "+k+".")
    check(datetime.fromisoformat(d["recorded"]).tzinfo is not None,"Missing timezone.")
    if d["report"] is not None:
        report(d["report"])
        expected = imported(d["report"])
        check(all(d[k]==expected[k] for k in ("subject","conditions","result","domain")),
              "Simulation summary does not match its source.")
    return d


def encode(d):
    raw = json.dumps(d,ensure_ascii=False,allow_nan=False,indent=2).encode()
    validate(raw)
    return raw


def imported(doc):
    cfg = report(doc)["motion"]
    g,w = cfg["governor"],cfg["flywheel"]
    conditions = "Target %d rpm. Load %g → %g N·m at 4 s. Gain %g, trim %g/s, lag %d ms."%(
        g["target"],w["load"],w["after"],g["gain"],g["trim"],g["lag"])
    return record("Controls","How closely does the shaft follow its target after a load change?",
                  conditions,summary(doc),tags="governor, speed, load, feedback",source=doc)


def summary(doc):
    lines = []
    for name,k in (("Full throttle","full"),("Governed","governed")):
        r = doc[k]
        line = "%s   •   %s"%(name,r["outcome"])
        if r[MAE] is not None:
            line += "\n4–8 s mean absolute error %.2f rpm   •   final second %.2f rpm"%(r[MAE],r[MEAN])
        else:
            line += " at %.3f s   •   incomplete interval"%r["seconds"]
        lines.append(line)
    return "\n".join(lines)


def changes(a,b,path=""):
    if isinstance(a,dict) and isinstance(b,dict):
        for key in sorted(set(a)|set(b)):
            yield from changes(a.get(key),b.get(key),path+"."+key)
    elif isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        for i,(x,y) in enumerate(zip(a,b)):
            yield from changes(x,y,path+"[%d]"%i)
    elif a!=b:
        yield "%s   %s → %s"%(path.lstrip("."),a,b)


def describe(d):
    fields = [d["domain"]+"    /    "+("Simulation" if d["report"] else "Owner observation"),
              d["recorded"]+"   "+d["tags"],d["subject"],d["conditions"],d["result"]]
    if d["lesson"]:
        fields.append("Owner note\n"+d["lesson"])
    return "\n\n".join(fields)


def compare(a,b):
    x,y = a["report"],b["report"]
    if not x or not y:
        return "Qualitative review only. Check units and conditions before drawing conclusions."
    diff = list(changes(x["motion"],y["motion"]))
    lines = ["Changed inputs"] + (diff or ["Identical motion inputs"])
    if any(r[k][MAE] is None for r in (x,y) for k in ("full","governed")):
        lines.append("Incomplete interval. No error comparison.")
    elif x["motion"]["governor"]["target"]!=y["motion"]["governor"]["target"]:
        lines.append("Different targets. Review each error against its own target.")
    else:
        lines.append("Change in governed mean absolute error   %+.3f rpm"%(y["governed"][MAE]-x["governed"][MAE]))
        if len(diff)>1:
            lines.append("Multiple inputs changed. No single cause established.")
    return "\n".join(lines)


class Memory(Collection):
    source = "eleanor-experiments-c69"
    validate = staticmethod(validate)

    def __init__(self,collection):
        self.lib = collection.lib

    @staticmethod
    def read(path):
        raw = read(path)
        validate(raw)
        return raw

    def recall(self,query="",states=("active",)):
        words = query.casefold().split()
        for key,title,version,state in self.records():
            if state not in states:
                continue
            rec,raw = self.retrieve(key)
            d = validate(raw)
            text = (rec.title+" "+describe(d)).casefold()
            if all(w in text for w in words):
                yield key,rec.title,rec.version_label,state,d
