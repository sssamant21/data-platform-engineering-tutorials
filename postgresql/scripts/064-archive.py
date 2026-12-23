#!/usr/bin/env python3
"""Local Linux lab only. One private archive directory per source history."""
import argparse
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

NAME = re.compile(r"(?:[0-9A-F]{24}(?:\.partial|\.[0-9A-F]{8}\.backup)?|[0-9A-F]{8}\.history)")


def regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("Expected a regular file")
    return os.fdopen(fd, "rb")


def archive(source, name, root):
    if not NAME.fullmatch(name) or source.name != name:
        raise ValueError("Unexpected archive name")
    info = root.lstat()
    if (not root.is_absolute() or root.resolve(strict=True) != root
            or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("Use a private, owned, canonical directory")
    if source.resolve(strict=True).is_relative_to(root):
        raise ValueError("Archive must be separate from source")
    dest = root / name
    with regular(source) as src:
        size = os.fstat(src.fileno()).st_size
        if not size:
            raise ValueError("Empty source")
        with tempfile.NamedTemporaryFile(dir=root, prefix=".pending-", delete=False) as tmp:
            stage = Path(tmp.name)
            try:
                shutil.copyfileobj(src, tmp, 1024 * 1024)
                tmp.flush()
                if tmp.tell() != size:
                    raise ValueError("Incomplete copy")
                os.fsync(tmp.fileno())
                try:
                    os.link(stage, dest)
                except FileExistsError:
                    with regular(dest) as old, regular(stage) as new:
                        while True:
                            chunk = new.read(1024 * 1024)
                            if chunk != old.read(1024 * 1024):
                                raise ValueError("Archive collision with different content")
                            if not chunk:
                                break
                        os.fsync(old.fileno())
            finally:
                stage.unlink()
    directory = os.open(root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("name")
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    archive(args.source, args.name, args.directory)
