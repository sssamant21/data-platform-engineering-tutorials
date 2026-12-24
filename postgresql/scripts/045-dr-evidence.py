"""Offline checks for the single-timeline Chapter 045 drill. No database writes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

wal = runpy.run_path(str(Path(__file__).with_name("044-pitr-evidence.py")))
check, lsn, filename = (wal[k] for k in ("check", "lsn", "filename"))


def orders(rows, incident):
    check(len(rows) == 1000 + int(incident), "Unexpected number of orders")
    for i, row in enumerate(rows, 1):
        cents = 1234 if i == 1001 else i % 1000
        state = "corrupted" if incident and i <= 100 else "valid"
        check(type(row[0]) is int and row == [i, state, f"{cents//100}.{cents%100:02}"],
              f"Unexpected order at position {i}")


def parse(raw):
    return json.loads(raw, object_pairs_hook=wal["unique"])


def audit(raw, receipt, src, archive):
    check(hashlib.sha256(raw).hexdigest() == receipt["manifest_sha256"], "Changed manifest")
    manifest = parse(raw)
    check(manifest["PostgreSQL-Backup-Manifest-Version"] == 2
          and str(manifest["System-Identifier"]) == receipt["system_id"] == src["system_id"]
          and receipt["primary_start"] == src["primary_start"]
          and receipt["wal_ranges"] == manifest["WAL-Ranges"], "Backup or primary mismatch")
    for phase in ("backup", "verify"):
        status = receipt["steps"][phase]["exit"]
        check(type(status) is int and status == 0, "Incomplete backup verification")
    entry, = manifest["WAL-Ranges"]
    timeline, size = entry["Timeline"], src["segment_bytes"]
    check(type(timeline) is int and 0 < timeline < 2**32, "Invalid timeline")
    check(type(size) is int and 2**20 <= size <= 2**30 and size & (size-1) == 0, "Segment size")
    start, end = lsn(entry["Start-LSN"]), lsn(entry["End-LSN"])
    target = lsn(src["target_lsn"])
    check(start < end < target < lsn(src["incident_flush"]) < lsn(src["late_flush"])
          <= lsn(src["switch_lsn"]), "Wrong backup or commit order")
    point = src["point"]
    check(re.fullmatch(r"ch045_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", point)
          and src["markers"] == {"before": point, "after": point}, "Missing source markers")
    orders(src["orders"], True)
    first, last = start // size, (target-1) // size
    check(filename(timeline, last, size) == src["segment"], "Wrong target branch or segment")
    for n in range(first, last+1):
        path = archive / filename(timeline, n, size)
        check(not path.is_symlink() and path.is_file() and path.stat().st_size == size,
              f"Missing or unexpected raw WAL file {path.name}")
    return last-first+1


def recovered(src, copy):
    wal["paused"](src, copy)
    orders(copy["orders"], False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "receipt", "source", "archive"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--paused", type=Path)
    args = parser.parse_args()
    source = parse(args.source.read_bytes())
    count = audit(args.manifest.read_bytes(), parse(args.receipt.read_bytes()), source, args.archive)
    print(f"Source and {count} raw WAL names and sizes match. Review replay logs for content.")
    print("Named target", source["point"], source["target_lsn"])
    if args.paused:
        recovered(source, parse(args.paused.read_bytes()))
        print("Paused evidence matches all 1,000 original orders. Reconcile order 1001 separately.")
