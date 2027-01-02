# SPDX-License-Identifier: GPL-3.0-only
"""Read-only location for the visible Founder caller guide. No position history."""
import json
import math
import os
import stat
import time
import unicodedata
from typing import NamedTuple

from velvet_interface.core.body_state import BodyStateStore
from velvet_interface.gnss_live_status import _validate_snapshot

MISSING = ("GPS unavailable", "Confirm your town and road", "Look for a landmark", "")
ERRORS = (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, AttributeError)


def _read(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("expected a regular file")
        raw = source.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("oversized input")
        return json.loads(raw.decode("utf8"))


def _number(value, low, high):
    return type(value) in (float, int) and low <= value <= high


def load_roads(path):
    """Optional local GeoJSON extract. Reject partial or ambiguous coverage data."""
    if path is None:
        return ()
    try:
        data = _read(path, 512 * 1024)
        if data["type"] != "FeatureCollection" or "crs" in data:
            return ()
        segments = []
        for item in data["features"]:
            name = item["properties"]["name"]
            shape = item["geometry"]
            points = shape["coordinates"]
            if (item["type"] != "Feature" or shape["type"] != "LineString"
                    or not isinstance(name, str) or not 1 <= len(name.strip()) <= 28
                    or not name.isprintable() or any(unicodedata.category(c).startswith("C") for c in name)
                    or not isinstance(points, list) or len(points) < 2):
                return ()
            previous = None
            for lon, lat in points:
                if not _number(lon, -180, 180) or not _number(lat, -90, 90):
                    return ()
                if previous is not None:
                    x, y = previous
                    if abs(x - lon) > .05 or abs(y - lat) > .05 or len(segments) >= 4096:
                        return ()
                    segments.append((name.strip(), x, y, lon, lat))
                previous = lon, lat
        return tuple(segments)
    except ERRORS:
        return ()


def nearby(roads, lat, lon):
    if abs(lat) >= 85:
        return "Road unknown"
    scale = 111320 * math.cos(math.radians(lat))
    names = set()
    for name, x, y, end_x, end_y in roads:
        if lat < min(y, end_y) - .001 or lat > max(y, end_y) + .001:
            continue
        dx, dy = (end_x - x) * scale, (end_y - y) * 111320
        px, py = (lon - x) * scale, (lat - y) * 111320
        length2 = dx*dx + dy*dy
        if not length2:
            continue
        t = max(0, min(1, (px*dx + py*dy) / length2))
        if math.hypot(px - t*dx, py - t*dy) <= 20:
            names.add(name)
            if len(names) > 1:
                return "Multiple roads nearby"
    return "Near " + names.pop() + " • verify" if names else "Road unknown"


def _coordinate(value, hemispheres):
    return "%.5f° %s" % (abs(value), hemispheres[value < 0])


class FreshLocation(NamedTuple):
    summary: str
    coordinates: str
    quality: str
    road: str


def location_lines(path, roads=(), *, wall=None, monotonic=None):
    return read_fix(path, roads, wall=wall, monotonic=monotonic)[0]


class Fix(NamedTuple):
    position: str
    wall: float
    monotonic: float
    lat: float
    lon: float
    accuracy: object


def read_fix(path, roads=(), *, wall=None, monotonic=None):
    try:
        document = _read(path, 1024 * 1024)
    except ERRORS:
        return MISSING, None
    return project_fix(document, roads, wall=wall, monotonic=monotonic)


def project_fix(document, roads=(), *, wall=None, monotonic=None):
    try:
        _validate_snapshot(document)
        store = BodyStateStore()
        store.apply_many(document["records"])
        now = time.monotonic() if monotonic is None else monotonic
        body = store.snapshot(now)
        sensor = next((s for s in body.sensors if s.module_id == "gnss-main"
                       and s.sensor_type == "gnss_fix"), None)
        if not sensor or sensor.health_state not in ("ONLINE", "RECOVERED"):
            return MISSING, None
        p = sensor.payload
        lat, lon = p.get("latitude"), p.get("longitude")
        if (p.get("has_fix") is not True or not _number(lat, -90, 90)
                or not _number(lon, -180, 180)):
            return MISSING, None
        if "fix_quality" in p and (type(p["fix_quality"]) is not int
                                   or p["fix_quality"] not in (1, 2, 4, 5)):
            return MISSING, None
        ages = (now - sensor.monotonic_time, (time.time() if wall is None else wall) - sensor.observed_at)
        if any(not 0 <= age <= 60 for age in ages):
            return MISSING, None
        age = max(ages)
        position = _coordinate(lat, "NS") + "   " + _coordinate(lon, "EW")
        fix = Fix(position, sensor.observed_at, sensor.monotonic_time, lat, lon,
                  p.get("horizontal_accuracy_m"))
        bad_health = any(h.module_id == sensor.module_id and h.state_after not in
                         ("ONLINE", "RECOVERED", "READY") for h in body.health_events)
        if bad_health or age >= min(3, sensor.stale_after_ms / 1000):
            return ("LAST KNOWN • %d s ago" % age, position,
                    "Current location unknown", "Verify road and landmark"), fix
        course, speed = p.get("course_deg"), p.get("speed_kmh")
        direction = "Course unknown"
        # GGA can inherit an older RMC course, and vice versa for dilution.
        if (p.get("sentence_type") == "RMC" and _number(speed, 5, 500)
                and _number(course, 0, 360) and course < 360):
            direction = "Travel " + ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((course+22.5)/45) % 8]
        accuracy = p.get("horizontal_accuracy_m")
        quality = "Accuracy unknown"
        if _number(accuracy, 0, 99999) and accuracy > 0:
            quality = "Accuracy ~%d m" % math.ceil(accuracy)
        elif p.get("sentence_type") == "GGA" and _number(p.get("horizontal_dilution"), .01, 99):
            quality += " • HDOP %.1f" % p["horizontal_dilution"]
        if accuracy is not None and (not _number(accuracy, 0, 20) or accuracy <= 0):
            road = "Road uncertain"
        else:
            road = nearby(roads, lat, lon)
        return FreshLocation("GPS • %d s ago • %s" % (age, direction), position, quality, road), fix
    except ERRORS:
        return MISSING, None
