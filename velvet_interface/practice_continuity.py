# SPDX-License-Identifier: GPL-3.0-only
"""One durable, non-executable interruption marker for a private Founder bench."""
import os
import stat

NAME = "temperance-practice-v1"
TEMP = NAME + ".new"
STAGES = {"check": b"check\n", "phone": b"phone\n"}


class PracticeMarker:
    """Hold a single writer lock for the lifetime of this practice panel."""
    def __init__(self, directory):
        import fcntl

        self.fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            info = os.fstat(self.fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError("Expected private owner directory")
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.state = self._load()
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def _load(self, name=NAME):
        try:
            source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except FileNotFoundError:
            return None
        with os.fdopen(source, "rb") as stream:
            info = os.fstat(source)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.getuid() or info.st_mode & 0o077):
                raise PermissionError("Invalid practice marker")
            data = stream.read(16)
            return next((stage for stage, token in STAGES.items() if token == data), "unknown")

    def save(self, stage):
        if self.fd is None or (self.state, stage) not in ((None, "check"), ("check", "phone")):
            raise ValueError("Invalid practice transition")
        # Do not remove unrelated contents or follow links in the staging path.
        previous = self._load(TEMP)
        if previous == "unknown":
            raise ValueError("Invalid staging file")
        if previous is not None:
            os.unlink(TEMP, dir_fd=self.fd)
        target = os.open(TEMP, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                         0o600, dir_fd=self.fd)
        with os.fdopen(target, "wb") as stream:
            stream.write(STAGES[stage])
            stream.flush()
            os.fsync(target)
        os.replace(TEMP, NAME, src_dir_fd=self.fd, dst_dir_fd=self.fd)
        os.fsync(self.fd)
        self.state = stage

    def clear(self):
        if self.fd is None:
            raise ValueError("Closed practice marker")
        if self.state is not None:
            os.unlink(NAME, dir_fd=self.fd)
            os.fsync(self.fd)
            self.state = None
