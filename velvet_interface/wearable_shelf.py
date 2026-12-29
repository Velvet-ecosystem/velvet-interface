# SPDX-License-Identifier: GPL-3.0-only
"""Validate C50 plans and project explicitly selected Velour records for Founder."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

SOURCE = "eleanor-wearable"
LIMIT = 32


def require(ok):
    if not ok:
        raise ValueError("Invalid wearable data or lineage")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def keys(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names.split()))


def dimensions(data, limits, digits=2):
    require(isinstance(data, dict) and data.keys() == limits.keys())
    for key, (low, high) in limits.items():
        n = data[key]
        require(type(n) in (int, float) and low <= n <= high and round(n, digits) == n)


def validate(raw):
    require(len(raw) <= 8192)
    plan = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    keys(plan, "kind v form board parts")
    form = plan["form"]
    keys(form, "kind v type mm")
    for obj, kind in ((plan, "velvet-flex"), (form, "velvet-form")):
        require(obj["kind"] == kind and type(obj["v"]) is int and obj["v"] == 1)
    require(form["type"] in ("ring", "band"))
    mm = form["mm"]
    if form["type"] == "ring":
        dimensions(mm, dict(bore=(10,45), rim=(1.5,15), height=(2,30), wall=(.5,5)), 1)
    else:
        dimensions(mm, dict(width=(25,150), length=(20,150), rim=(2,25),
                            height=(2,60), wall=(.5,10)), 1)
    require(min(mm["rim"], mm["height"]) > 2 * mm["wall"])
    dimensions(plan["board"], dict(width=(.1,60), thickness=(.01,5), offset=(.01,25),
                                   seam=(.1,500), minimum=(.1,500)))
    require(isinstance(plan["parts"], list) and 1 <= len(plan["parts"]) <= 12)
    for part in plan["parts"]:
        keys(part, "name position length width height")
        require(isinstance(part["name"], str) and
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,19}", part["name"]))
        dimensions({k:v for k,v in part.items() if k != "name"},
                   dict(position=(0,100), length=(.1,100), width=(.1,60), height=(.01,25)))
    return plan


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"lib_[0-9a-f]{32}", value))


def decode(payload):
    require(len(payload) <= 400000)
    doc = json.loads(payload.decode("utf8"), object_pairs_hook=unique)
    keys(doc, "schema exported records")
    require(doc["schema"] == "velour.wearables.v1")
    datetime.strptime(doc["exported"], "%Y-%m-%dT%H:%M:%SZ")
    rows = doc["records"]
    require(isinstance(rows, list) and len(rows) <= LIMIT)
    seen = set()
    for row in rows:
        keys(row, "id title version state parent hash data")
        identifier(row["id"])
        if row["parent"] is not None:
            identifier(row["parent"])
        require(row["id"] not in seen and row["parent"] != row["id"])
        seen.add(row["id"])
        require(row["state"] in ("active", "superseded"))
        for text in (row["title"], row["version"]):
            require(isinstance(text, str) and text.strip() and len(text) <= 60 and text.isprintable())
        raw = base64.b64decode(row.pop("data"), validate=True)
        require(hashlib.sha256(raw).hexdigest() == row["hash"])
        row["plan"] = validate(raw)
    return doc


def read_shelf(path):
    require(path.is_absolute() and not path.is_symlink() and path.is_file())
    with path.open("rb") as stream:
        return decode(stream.read(400001))


def export(library, ids, directory):
    """Operator-only projection. Older revisions need explicit selection too."""
    require(len(ids) <= LIMIT and directory.is_dir())
    rows = []
    for requested in ids:
        identifier(requested)
        item = library.inspect(requested)
        require(item.item_id == requested and item.source == SOURCE)
        require(re.fullmatch(r"[0-9a-f]{64}", item.sha256))
        path = library.archive_dir / item.sha256[:2] / item.sha256
        require(path.resolve() == path.absolute() and path.is_file())
        with path.open("rb") as stream:
            raw = stream.read(8193)
        require(len(raw) <= 8192)
        rows.append(dict(id=requested, title=item.title, version=item.version_label,
                         state=item.lifecycle_state, parent=item.supersedes_item_id,
                         hash=item.sha256, data=base64.b64encode(raw).decode("ascii")))
    payload = json.dumps(dict(schema="velour.wearables.v1", records=rows,
                              exported=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))).encode()
    decode(payload)
    target = directory / "wearables-c52.json"
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temp:
        try:
            temp.write(payload)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return target


def main():
    from velours_library.catalog import Library
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("items", nargs="+", help="Full published item IDs, or CLEAR")
    args = parser.parse_args()
    require((args.root / "catalog/library.sqlite3").is_file())
    print(export(Library(args.root.resolve()), [] if args.items == ["CLEAR"] else args.items, args.out))


if __name__ == "__main__":
    main()
