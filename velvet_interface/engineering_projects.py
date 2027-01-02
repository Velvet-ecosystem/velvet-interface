# SPDX-License-Identifier: GPL-3.0-only
"""Private, portable engineering revisions. Files are opaque and never executed."""
import hashlib
from io import BytesIO
import json
import re
from zipfile import BadZipFile, ZipFile, ZIP_STORED

from velvet_interface.private_wearables import Collection, check
from velvet_interface.wearable_shelf import unique

CATEGORIES = ("PCB and electrical", "Mechanical assembly", "Jewellery",
              "3D printing", "Vehicle modification", "Live steam locomotive")
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 32
FORMAT = "velvet.engineering.bundle.v1"


def filename(name):
    check(isinstance(name, str) and 1 <= len(name) <= 120 and name.isprintable()
          and not re.search(r'[\\/:*?"<>|]', name) and name[0] not in ". "
          and name[-1] not in ". " and not re.match(
              r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)", name, re.I),
          "Use plain attachment names without folders or special characters.")


def metadata(category, notes, files):
    check(category in CATEGORIES and isinstance(notes, str) and len(notes) <= 8000,
          "Choose a project type and keep notes under 8,001 characters.")
    check(1 <= len(files) <= MAX_FILES and sum(map(len, files.values())) <= MAX_BYTES,
          "Attach 1–32 files totalling at most 32 MiB.")
    seen = set()
    entries = []
    for name, data in files.items():
        filename(name)
        check(name.casefold() not in seen, "Duplicate attachment name.")
        seen.add(name.casefold())
        entries.append(dict(name=name, size=len(data), sha256=hashlib.sha256(data).hexdigest()))
    return dict(schema=FORMAT, category=category, notes=notes, files=entries)


def bundle(category, notes, files):
    manifest = metadata(category, notes, files)
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_STORED) as archive:
        archive.writestr("project.json", json.dumps(manifest, ensure_ascii=False).encode())
        for name, data in files.items():
            archive.writestr("files/" + name, data)
    return stream.getvalue()


def unpack(raw):
    check(len(raw) <= MAX_BYTES + 131072, "Project exceeds size limit.")
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            check(2 <= len(entries) <= MAX_FILES + 1 and entries[0].filename == "project.json"
                  and entries[0].file_size <= 65536
                  and all(e.compress_type == ZIP_STORED and not e.flag_bits & 1
                          and e.file_size == e.compress_size for e in entries)
                  and sum(e.file_size for e in entries[1:]) <= MAX_BYTES,
                  "Unexpected project structure.")
            doc = json.loads(archive.read(entries[0]).decode(), object_pairs_hook=unique)
            files = {}
            for entry in entries[1:]:
                name = entry.filename[6:]
                filename(name)
                check(entry.filename == "files/" + name and name not in files,
                      "Unexpected attachment path.")
                files[name] = archive.read(entry)
            check(isinstance(doc, dict) and doc == metadata(doc.get("category"), doc.get("notes"), files),
                  "Attachment inventory or digest mismatch.")
            return doc, files
    except BadZipFile as exc:
        raise ValueError("Damaged project archive.") from exc


def read_bundle(path):
    check(path.is_file() and not path.is_symlink(), "Missing project file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 131073)
    unpack(raw)
    return raw


class Projects(Collection):
    source = "eleanor-engineering-c54"
    suffix = ".zip"
    validate = staticmethod(unpack)
    read = staticmethod(read_bundle)

    def __init__(self, collection):
        self.lib = collection.lib
