# SPDX-License-Identifier: GPL-3.0-only
"""Display-only recovery. The last sample is scoped to a single GPS reveal."""
import math
import time

from .emergency_location import ERRORS, FreshLocation, MISSING, _number, _read, read_fix


def landmarks(path):
    if path is None:
        return ()
    try:
        data = _read(path, 256 * 1024)
        if (data["type"] != "FeatureCollection" or "crs" in data
                or type(data["features"]) is not list or len(data["features"]) > 1024):
            return ()
        result = []
        for feature in data["features"]:
            name = feature["properties"]["name"]
            geo = feature["geometry"]
            lon, lat = geo["coordinates"]
            if (feature["type"] != "Feature" or geo["type"] != "Point"
                    or type(geo["coordinates"]) is not list
                    or not _number(lat, -90, 90) or not _number(lon, -180, 180)
                    or type(name) is not str or not name.isprintable()
                    or not 1 <= len(name.strip()) <= 24):
                return ()
            result.append((name.strip(), lat, lon))
        return tuple(result)
    except ERRORS:
        return ()


def hint(points, fix):
    manual = "Verify a visible sign or landmark"
    if not _number(fix.accuracy, 0, 20) or not fix.accuracy:
        return manual
    found = None
    scale = math.cos(math.radians(fix.lat))
    for name, lat, lon in points:
        dx = ((lon - fix.lon + 180) % 360 - 180) * scale
        if math.hypot(dx, lat - fix.lat) * 111320 <= 100:
            if found is not None:
                return "Several landmarks nearby • verify"
            found = name
    return "Nearby • " + found + " • verify" if found else manual


def spoken(position):
    # Only the internally formatted coordinate pair reaches the speech engine.
    compass = {"N": "north", "S": "south", "E": "east", "W": "west"}
    digits = "zero one two three four five six seven eight nine".split()

    def number(value):
        return " ".join("point" if c == "." else digits[int(c)] for c in value[:-1])

    lat, ns, lon, ew = position.split()
    return ("Last recorded GPS position. Verify location. Latitude " + number(lat)
            + " degrees " + compass[ns] + ". Longitude " + number(lon)
            + " degrees " + compass[ew] + ".")


class Recovery:
    def __init__(self, points=()):
        self.points = points
        self.clear()

    def clear(self):
        self.fix = None
        self.lost = False
        self.prompt = "Give your town, road and nearest landmark."

    def update(self, path, roads=(), *, reading=False, wall=None, monotonic=None):
        wall = time.time() if wall is None else wall
        now = time.monotonic() if monotonic is None else monotonic
        if not reading:
            lines, fix = read_fix(path, roads, wall=wall, monotonic=now)
            if fix and (not self.fix or (fix.monotonic >= self.fix.monotonic
                                         and fix.wall >= self.fix.wall)):
                newer = self.fix is None or fix.monotonic > self.fix.monotonic
                if newer or not self.lost:
                    self.fix = fix
                if isinstance(lines, FreshLocation) and (newer or not self.lost):
                    self.lost = False
                    self.prompt = hint(self.points, fix)
                    return lines
            self.lost = True
        if self.fix:
            ages = wall - self.fix.wall, now - self.fix.monotonic
            if all(0 <= age < 60 for age in ages):
                self.prompt = "Verify a visible sign or landmark"
                return ("LAST KNOWN • %d s ago" % max(ages), self.fix.position,
                        "Current location unknown", "Verify road and landmark")
        self.clear()
        return MISSING
