"""Evaluate a trusted summary of latest attempts. Never operates on PostgreSQL."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

# Illustrative thresholds shared with the lab. Alert at the boundary.
LIMITS = {"observed": timedelta(minutes=15), "backup": timedelta(hours=24),
          "restore": timedelta(days=30)}


def require(condition):
    if not condition:
        raise ValueError("Missing or inconsistent evidence")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def timestamp(value, ceiling):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value))
    result = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(result <= ceiling)
    return result


def evaluate(data, expected, now):
    require(isinstance(data, dict) and isinstance(expected, str) and expected.strip()
            and data["system_id"] == expected)
    observed = timestamp(data["observed"], now)
    alerts = []
    if now - observed >= LIMITS["observed"]:
        alerts.append("stale snapshot")
    ids = {}
    for name, flags in (("backup", ("completed", "integrity", "wal_checked")),
                        ("restore", ("isolated", "target_reached", "data_checks", "application_checks"))):
        item = data[name]
        require(isinstance(item, dict) and item["system_id"] == expected)
        for key in ("backup_id", "evidence_id"):
            require(isinstance(item[key], str) and item[key].strip())
        ids[name] = item["backup_id"]
        when = timestamp(item["finished"], observed)
        if now - when >= LIMITS[name]:
            alerts.append("stale " + name)
        for flag in flags:
            require(type(item[flag]) is bool)
            if not item[flag]:
                alerts.append(name + " failed " + flag)
    if ids["backup"] == ids["restore"]:
        require(data["backup"]["finished"] <= data["restore"]["finished"])
    return alerts, ids["backup"] == ids["restore"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("--system-id", required=True)
    args = parser.parse_args()
    try:
        with args.summary.open("rb") as fh:
            raw = fh.read(65537)
        require(len(raw) <= 65536)
        alerts, same = evaluate(json.loads(raw, object_pairs_hook=unique),
                                args.system_id, datetime.now(timezone.utc))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("UNKNOWN invalid, missing or inconsistent evidence", file=sys.stderr)
        return 2
    if alerts:
        print("ALERT " + ", ".join(alerts))
        return 1
    print("Summary checks passed. Independent records and WAL coverage still require review.")
    if not same:
        print("The drill covered another backup. Latest backup restore remains unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
