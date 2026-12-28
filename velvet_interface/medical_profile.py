# SPDX-License-Identifier: GPL-3.0-only
"""Private, offline Founder cards. No Runtime authority or transport."""
import argparse
import fcntl
import json
import os
import stat
import sys
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timezone
from getpass import getpass
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FIELDS = {
    "name": "Name",
    "conditions": "Known conditions",
    "allergies": "Allergies",
    "medications": "Medications",
    "plan": "Individual emergency instructions",
    "contact": "Contact alias and relationship",
}
SOURCES = ("Self report", "Caregiver report", "Clinician document")
HEADER = b"velvet.temperance.card.v1\x00"


def check(ok):
    if not ok:
        raise ValueError("Card unavailable")


def validate(profile):
    check(set(profile) == {"label", "consent", "review_by", "facts"})
    label = profile["label"]
    check(type(label) is str and label.isprintable() and label.strip() and len(label) <= 32)
    check(type(profile["consent"]) is bool)
    check(date.fromisoformat(profile["review_by"]).isoformat() == profile["review_by"])
    facts = profile["facts"]
    check(type(facts) is dict and facts and set(facts) <= set(FIELDS))
    for item in facts.values():
        check(set(item) == {"text", "source", "share"})
        value = item["text"]
        check(type(value) is str and value.isprintable() and value.strip() and len(value) <= 500)
        check(item["source"] in SOURCES and type(item["share"]) is bool)


def _key(password, salt):
    check(14 <= len(password) <= 256)
    return Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(password.encode())


class Vault:
    def __init__(self, root, slot):
        check(type(slot) is int and 1 <= slot <= 6)
        self.root = Path(root)
        self.path = self.root / ("card-%d.vmc" % slot)
        self.context = HEADER + bytes([slot])

    @contextmanager
    def _locked(self):
        fd = os.open(self.root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            check(info.st_uid == os.geteuid() and not info.st_mode & 0o077)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield fd
        finally:
            os.close(fd)

    def _read(self):
        fd = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                  and info.st_uid == os.geteuid() and not info.st_mode & 0o077)
            blob = stream.read(65537)
            check(44 < len(blob) <= 65536)
            return blob

    def _open(self, blob, key):
        raw = AESGCM(key).decrypt(blob[16:28], blob[28:], self.context)
        data = json.loads(raw.decode())
        validate(data["profile"])
        return data

    def _write(self, fd, data, salt, key, event):
        data["receipts"] = (data["receipts"] + [[datetime.now(timezone.utc).isoformat(),
                                                event, data["version"]]])[-32:]
        nonce = os.urandom(12)
        raw = json.dumps(data, ensure_ascii=False).encode()
        blob = salt + nonce + AESGCM(key).encrypt(nonce, raw, self.context)
        check(len(blob) <= 65536)
        tmp, name = tempfile.mkstemp(dir=self.root)
        try:
            with os.fdopen(tmp, "wb") as stream:
                stream.write(blob)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            os.fsync(fd)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        return blob

    def load(self, password):
        with self._locked():
            blob = self._read()
        key = _key(password, blob[:16])
        return self._open(blob, key), blob, key

    def save(self, password, profile, previous=None):
        validate(profile)
        salt = os.urandom(16)
        key = _key(password, salt)
        old = self.load(password) if previous is not None else None
        with self._locked() as fd:
            if old is None:
                check(not os.path.lexists(self.path))
                data = {"version": 0, "receipts": []}
            else:
                data, blob, _ = old
                check(self._read() == blob == previous)
            data["profile"] = profile
            data["version"] += 1
            self._write(fd, data, salt, key, "profile_saved")

    def unlock(self, password):
        data, blob, key = self.load(password)
        profile = data["profile"]
        check(profile["consent"] and date.today() <= date.fromisoformat(profile["review_by"]))
        approved = [FIELDS[k] for k in FIELDS if profile["facts"].get(k, {}).get("share")]
        check(approved)
        return Preview(self, blob, key, profile["label"], approved, profile["review_by"])


class Preview:
    def __init__(self, vault, blob, key, label, fields, review_by):
        self.vault, self.blob, self.key = vault, blob, key
        self.label, self.fields = label, fields
        self.review_by = date.fromisoformat(review_by)

    def current(self):
        with self.vault._locked():
            return date.today() <= self.review_by and self.vault._read() == self.blob

    def reveal(self):
        return self._project("card_authorized")

    def authorize_helper(self):
        return self._project("helper_delegated")

    def _project(self, event):
        key, self.key = self.key, None
        check(key is not None)
        with self.vault._locked() as fd:
            check(self.vault._read() == self.blob)
            data = self.vault._open(self.blob, key)
            profile = data["profile"]
            check(profile["consent"] and date.today() <= date.fromisoformat(profile["review_by"]))
            rows = []
            for field, title in FIELDS.items():
                fact = profile["facts"].get(field)
                if fact and fact["share"]:
                    rows.append(title + "  ·  " + fact["source"] + "\n" + fact["text"])
            check(rows)
            self.blob = self.vault._write(fd, data, self.blob[:16], key, event)
        self.label = ""
        return "\n\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description="Manage a local Temperance card privately.")
    parser.add_argument("operation", choices=("create", "review", "replace", "suspend"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("slot", type=int, choices=range(1, 7))
    args = parser.parse_args()
    try:
        check(sys.stdin.isatty() and sys.stdout.isatty())
        vault = Vault(args.directory, args.slot)
        password = getpass("Profile passphrase (14–256 characters): ")
        previous = None
        if args.operation == "create":
            check(password == getpass("Repeat passphrase: "))
        else:
            data, previous, _ = vault.load(password)
            if args.operation == "review":
                print(json.dumps(data, indent=2, ensure_ascii=False))
                return 0
            if args.operation == "suspend":
                data["profile"]["consent"] = False
                vault.save(password, data["profile"], previous)
                return 0
        profile = {"label": input("Private label for owner confirmation: ").strip(),
                   "review_by": input("Review by (YYYY-MM-DD): ").strip(), "facts": {}}
        for field, title in FIELDS.items():
            value = input(title + " (blank to omit): ").strip()
            if value:
                source = input("1 self report, 2 caregiver report, 3 clinician document: ")
                check(source in ("1", "2", "3"))
                share = input("Include on responder card? Type YES to approve: ") == "YES"
                profile["facts"][field] = dict(text=value, source=SOURCES[int(source)-1], share=share)
        profile["consent"] = input("Consent to display approved fields? Type YES: ") == "YES"
        validate(profile)
        print(json.dumps(profile, indent=2, ensure_ascii=False))
        check(input("Save this complete profile? Type SAVE: ") == "SAVE")
        vault.save(password, profile, previous)
        print("Saved locally.")
        return 0
    except (Exception, KeyboardInterrupt):
        print("Operation incomplete. Check the private directory, profile and inputs.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
