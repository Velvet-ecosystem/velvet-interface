# SPDX-License-Identifier: GPL-3.0-only
"""Private engineering collection. Launch only from the owner's OS session."""
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from velvet_interface.wearable_shelf import SOURCE, identifier, validate


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_plan(path):
    check(path.is_file() and not path.is_symlink(), "Select a regular JSON file.")
    with path.open("rb") as stream:
        data = stream.read(8193)
    validate(data)
    return data


class Collection:
    source = SOURCE
    suffix = ".json"
    read = staticmethod(read_plan)
    validate = staticmethod(validate)

    def __init__(self, root):
        from velours_library.catalog import Library
        check(root.is_absolute() and root.resolve() == root, "Use an absolute, local path without links.")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        stat = root.stat()
        check(stat.st_uid == os.geteuid() and stat.st_mode & 0o077 == 0,
              "The private directory must belong to this account and have mode 0700.")
        marker = root / ".eleanor-c53"
        if not marker.exists():
            check(not any(root.iterdir()), "Use a fresh private directory.")
            marker.touch(mode=0o600, exist_ok=False)
        check(marker.is_file() and not marker.is_symlink(), "Invalid collection marker.")
        self.lib = Library(root)

    def records(self):
        drafts = self.lib.list_candidates("staged")
        items = self.lib.list_items()
        return [(r.candidate_id, r.title, r.version_label, "draft") for r in reversed(drafts)
                if r.source == self.source] + [
            (r.item_id, r.title, r.version_label, r.lifecycle_state)
            for r in reversed(items) if r.source == self.source]

    def retrieve(self, key):
        if re.fullmatch(r"cand_[0-9a-f]{32}", key):
            rec = self.lib.inspect_candidate(key)
            check(rec.candidate_id == key and rec.state == "staged", "Draft no longer pending.")
            path = self.lib.incoming_dir / (key + self.suffix)
            check(str(path) == rec.staged_path, "Draft location mismatch.")
        else:
            identifier(key)
            rec = self.lib.inspect(key)
            check(rec.item_id == key, "Revision not found.")
            path = self.lib.archive_dir / rec.sha256[:2] / rec.sha256
        check(rec.source == self.source and re.fullmatch(r"[0-9a-f]{64}", rec.sha256)
              and path.resolve() == path, "Unexpected project source or path.")
        raw = self.read(path)
        check(hashlib.sha256(raw).hexdigest() == rec.sha256, "Content changed. Review blocked.")
        return rec, raw

    def version(self, name, parent):
        check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,47}", name),
              "Use a short project name with letters, numbers and simple punctuation.")
        if parent:
            identifier(parent)
            rec, _ = self.retrieve(parent)
            check(rec.lifecycle_state == "active" and not rec.superseded_by_item_id,
                  "Open the current revision first, or choose a new name.")
            check(rec.title == name and re.fullmatch(r"v[1-9][0-9]*", rec.version_label),
                  "Project or version mismatch.")
            return "v%d" % (int(rec.version_label[1:]) + 1)
        check(not any(r.title.casefold() == name.casefold() for r in self.lib.list_items()
                      if r.source == self.source),
              "Project exists. Retrieve its active revision first.")
        return "v1"

    def stage(self, name, raw, parent=None):
        self.validate(raw)
        label = self.version(name, parent)
        with TemporaryDirectory(dir=self.lib.root) as tmp:
            path = Path(tmp) / ("plan" + self.suffix)
            path.write_bytes(raw)
            return self.lib.stage(path, title=name, source=self.source, version_label=label,
                                  trust_class="owner", supersedes_item_id=parent).candidate_id

    def publish(self, key, reviewed):
        check(key.startswith("cand_"), "Select a saved draft.")
        rec, _ = self.retrieve(key)
        check(rec == reviewed, "Draft changed since review.")
        check(self.version(rec.title, rec.supersedes_item_id) == rec.version_label,
              "Revision changed. Retrieve the latest project.")
        return self.lib.publish(key).item_id
