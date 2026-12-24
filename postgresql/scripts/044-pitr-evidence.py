"""Offline evidence checks for one full backup on a single unchanged timeline."""
import argparse
import json
from pathlib import Path
import re


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def lsn(value):
    check(re.fullmatch(r"[0-9A-F]{1,8}/[0-9A-F]{1,8}", value), "Invalid LSN")
    hi, lo = value.split("/")
    return int(hi, 16) * 2**32 + int(lo, 16)


def filename(timeline, number, size):
    log, index = divmod(number, 2**32 // size)
    return f"{timeline:08X}{log:08X}{index:08X}"


def inventory(manifest, source, archive):
    check(manifest["PostgreSQL-Backup-Manifest-Version"] == 2
          and str(manifest["System-Identifier"]) == source["system_id"], "Wrong backup")
    entry, = manifest["WAL-Ranges"]
    timeline = entry["Timeline"]
    check(type(timeline) is int and 0 < timeline < 2**32, "Invalid timeline")
    size = source["segment_bytes"]
    check(type(size) is int and 2**20 <= size <= 2**30 and size & (size-1) == 0, "Segment size")
    start, end, target = map(lsn, (entry["Start-LSN"], entry["End-LSN"], source["target_lsn"]))
    check(start < end < target <= lsn(source["switch_lsn"]), "Backup must finish before target")
    point = source["point"]
    check(re.fullmatch(r"ch044_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", point)
          and source["markers"] == {"before": point, "after": point}, "Source markers")
    first, last = start // size, (target-1) // size
    check(filename(timeline, last, size) == source["segment"], "Wrong timeline or segment")
    for number in range(first, last+1):
        path = archive / filename(timeline, number, size)
        check(not path.is_symlink() and path.is_file() and path.stat().st_size == size,
              f"Missing or unexpected raw segment {path.name}")
    return last-first+1


def paused(source, copy):
    check(copy["system_id"] == source["system_id"] and copy["database"] == "ops_lab", "Wrong copy")
    check(copy["recovering"] is True and copy["state"] == "paused"
          and copy["action"] == "pause" and copy["timeline"] == "current", "Not paused as planned")
    check(copy["point"] == source["point"] and lsn(copy["replay_lsn"]) == lsn(source["target_lsn"]),
          "Unexpected recovery point")
    check(copy["markers"] == {"before": source["point"]}, "Wrong recovered rows")


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "Duplicate JSON key")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("manifest", "source", "archive"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--paused", type=Path)
    args = parser.parse_args()

    def read(path):
        return json.loads(path.read_bytes(), object_pairs_hook=unique)

    source = read(args.source)
    count = inventory(read(args.manifest), source, args.archive)
    print(f"{count} raw WAL names and lengths matched. Contents need replay verification.")
    if args.paused:
        paused(source, read(args.paused))
        print("Paused replay and marker evidence match. Review recovery logs and application checks.")
