# SPDX-License-Identifier: GPL-3.0-only
"""Speed feedback and an ideal throttle adapter for the C66 pressure model."""
import csv
import math
from . import assembly, indicator, flywheel


def settings(target=25,gain=1.2,trim=2.,lag=80):
    return dict(target=target,gain=gain,trim=trim,lag=lag)


def check(s):
    assembly.require(isinstance(s,dict) and set(s)==set(settings()))
    for k,lo,hi in (("target",5,200),("gain",0,4),("trim",0,6),("lag",10,500)):
        assembly.require(assembly.number(s[k],lo,hi))
        if k in ("target","lag"):
            assembly.require(type(s[k]) is int)


def clamp(x):
    return max(0.,min(1.,x))


class Regulator:
    """Accept measured rpm and elapsed seconds, return a fractional opening."""
    def __init__(self,s):
        check(s)
        self.s = dict(s)
        self.opening = 1.
        self.bias = .5

    def step(self,rpm,dt):
        s = self.s
        error = .5*(1-(rpm/s["target"])**2)
        prop = s["gain"]*error
        trial = self.bias+prop
        if not ((trial>=1 and error>0) or (trial<=0 and error<0)):
            self.bias = clamp(self.bias+s["trim"]*error*dt)
        demand = clamp(self.bias+prop)
        self.opening += (demand-self.opening)*(-math.expm1(-1000*dt/s["lag"]))
        return self.opening


class Throttle:
    def __init__(self,cfg,full):
        self.full = full
        self.direction = full.direction
        self.closed = indicator.Study(dict(cfg,indicator=dict(cfg["indicator"],
                                      supply=cfg["indicator"]["exhaust"])))
        self.control = Regulator(cfg["governor"])
        self.history = [1.]

    def step(self,rpm,dt):
        self.history.append(self.control.step(rpm,dt))

    def read(self,angle):
        a = self.closed.read(angle)[1]
        return (),a+self.control.opening*(self.full.read(angle)[1]-a)


class Comparison:
    def __init__(self,cfg,full,baseline,hz=1000):
        self.base = baseline
        self.target = cfg["governor"]["target"]
        self.hz = hz
        adapter = Throttle(cfg,full)
        self.rows = flywheel.run(adapter,cfg["flywheel"],hz,adapter.step)
        self.openings = adapter.history

    def mean(self,rows):
        if rows[-1].time<8 or rows[-1].state!="Still turning":
            return None
        return sum(r.rpm for r in rows[-self.hz:])/self.hz

    def save(self,path):
        with open(path,"x",encoding="utf-8-sig",newline="") as file:
            w = csv.writer(file)
            w.writerow(["Mode","Seconds","RPM","Target rpm","Throttle %","Load Nm",
                        "Indicated Nm","Master deg","State"])
            for mode,rows in (("Full",self.base),("Governed",self.rows)):
                for i,r in enumerate(rows):
                    u = 1 if mode=="Full" else self.openings[i]
                    w.writerow([mode,round(r.time,8),round(r.rpm,6),self.target,round(100*u,5),
                                r.load,round(r.drive,6),round(r.master,6),r.state])

    def metrics(self,rows):
        final = self.mean(rows)
        result = dict(outcome=rows[-1].state,seconds=rows[-1].time,peak=max(r.rpm for r in rows),
                      final_second_mean_rpm=final,post_step_mean_absolute_error_rpm=None)
        if final is not None:
            post = rows[4*self.hz:-1]
            result["post_step_mean_absolute_error_rpm"] = sum(abs(r.rpm-self.target) for r in post)/len(post)
        return result

    def report(self,path,cfg):
        import json
        doc = dict(schema="eleanor.governor.1",model="C68 ideal pressure interpolation",
                   motion=cfg,hz=self.hz,load_step_seconds=4,full=self.metrics(self.base),
                   governed=self.metrics(self.rows))
        with open(path,"x",encoding="utf-8") as f:
            json.dump(doc,f,indent=2,allow_nan=False)
