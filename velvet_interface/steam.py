# SPDX-License-Identifier: GPL-3.0-only
"""Ideal reversible distribution referenced to actual piston travel."""
import csv
from . import assembly, motion, timing

GEARS = {"Forward": -1, "Neutral": 0, "Reverse": 1}
STATES = ("Admission", "Expansion", "Exhaust", "Compression", "Isolated")


def settings(gear="Forward", cutoff=45, release=90, compression=85):
    return dict(gear=gear, cutoff=cutoff, release=release, compression=compression)


def check(s):
    assembly.require(isinstance(s, dict) and set(s) == set(settings()))
    assembly.require(isinstance(s["gear"], str) and s["gear"] in GEARS)
    assembly.require(all(type(s[k]) is int and 1 <= s[k] <= 99
                         for k in ("cutoff", "release", "compression")))
    assembly.require(s["cutoff"] < s["release"], "Cutoff must precede release.")


def state(s, growing, volume):
    if s["gear"] == "Neutral":
        return "Isolated"
    if growing:
        if volume < s["cutoff"]:
            return "Admission"
        return "Expansion" if volume < s["release"] else "Exhaust"
    return "Exhaust" if 100-volume < s["compression"] else "Compression"


def sample(bank, master, s):
    local = (master + bank["phase"]) % 360
    # At local zero the piston is at the right stop. The right space opens first.
    right_grows = (GEARS[s["gear"]] * local) % 360 < 180
    x = motion.solve(bank, local)[2]
    travel = max(0., min(2*bank["radius"], x-bank["length"]+bank["radius"]))
    left = round(50*travel/bank["radius"], 9)
    return (local, travel, state(s, not right_grows, left),
            state(s, right_grows, round(100-left, 9)))


def save(path, cfg):
    s = cfg["steam"]
    check(s)
    direction = GEARS[s["gear"]]
    with open(path, "x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["Gear","Cutoff %","Release %","Compression %","Time s",
                         "Master deg","Cylinder","Local deg","Travel mm","Left","Right"])
        for n in range(360):
            master = ((direction or 1)*n) % 360
            elapsed = round(n/abs(6*motion.speed(cfg)), 7) if direction else ""
            for i, bank in enumerate(timing.banks(cfg)):
                local, travel, left, right = sample(bank, master, s)
                writer.writerow([s["gear"],s["cutoff"],s["release"],s["compression"],
                                 elapsed,master,chr(65+i),local,round(travel,6),left,right])
