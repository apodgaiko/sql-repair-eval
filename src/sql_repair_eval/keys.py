import logging
import os
import re
import stat
from pathlib import Path


def read_key(path):
    path = Path(path)
    directory = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check(directory, stat.S_IFDIR | 0o700)
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            check(fd, stat.S_IFREG | 0o600)
            value = os.read(fd, 4097).removesuffix(b"\n")
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    if not re.fullmatch(rb"[!-~]{1,4095}", value):
        raise ValueError("invalid key")
    return value.decode("ascii")


def check(fd, mode):
    s = os.fstat(fd)
    if s.st_uid != os.getuid() or s.st_mode != mode or (stat.S_ISREG(mode) and s.st_nlink != 1):
        raise PermissionError("unsafe owner, link count or permissions")


def scrub(text, key=""):
    if key:
        text = text.replace(key, "[redacted]")
    return re.sub(r"(?i)bearer\s+\S+|sk-[\w-]{8,}", "[redacted]", text)


class SafeFormatter(logging.Formatter):
    def __init__(self, key):
        super().__init__()
        self.key = key

    def format(self, record):
        return scrub(super().format(record), self.key)
