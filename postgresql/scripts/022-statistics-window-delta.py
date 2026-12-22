#!/usr/bin/env python3
"""Compare PostgreSQL 18 schema-v2 database samples without bridging known epochs."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import ipaddress
import json
from pathlib import Path
import re

COUNTERS = ("xact_commit", "xact_rollback", "blks_read", "blks_hit",
            "temp_files", "temp_bytes", "deadlocks")
IDENTITY = ("source_id", "server_addr", "server_port", "server_version_num",
            "postmaster_start", "in_recovery", "database_oid", "database_name",
            "track_counts", "stats_fetch_consistency", "stats_reset")
FIELDS = {"schema_version", "sampled_at", "snapshot_at", "counters", "gauges", *IDENTITY}
MAX_BYTES = 65536
MAX_CAPTURE_LAG = Decimal(10)


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value):
        raise ValueError("timestamp requires ISO date/time, explicit offset and microsecond precision or coarser")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def seconds_between(a, b):
    elapsed = timestamp(b) - timestamp(a)
    return Decimal(elapsed.days * 86400 + elapsed.seconds) + Decimal(elapsed.microseconds) / 1000000


def integer(value, name, minimum=0, maximum=2**63-1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in {minimum}..{maximum}")


def validate(sample):
    if not isinstance(sample, dict) or type(sample.get("schema_version")) is not int or sample["schema_version"] != 2:
        raise ValueError("unsupported sample schema; collect a fresh schema-v2 pair")
    if set(sample) != FIELDS:
        raise ValueError("sample field set mismatch")
    if not isinstance(sample["source_id"], str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", sample["source_id"]):
        raise ValueError("nonempty verified source_id label required")
    if not isinstance(sample["database_name"], str) or not sample["database_name"].strip() or "\x00" in sample["database_name"]:
        raise ValueError("nonempty database_name required")
    if (sample["server_addr"] is None) != (sample["server_port"] is None):
        raise ValueError("socket endpoint must have both address and port null")
    if sample["server_addr"] is not None:
        if not isinstance(sample["server_addr"], str) or "%" in sample["server_addr"]:
            raise ValueError("invalid server_addr")
        ipaddress.ip_address(sample["server_addr"])
        integer(sample["server_port"], "server_port", 1, 65535)
    integer(sample["database_oid"], "database_oid", 1, 2**32-1)
    integer(sample["server_version_num"], "server_version_num", 180000, 189999)
    if type(sample["in_recovery"]) is not bool:
        raise ValueError("in_recovery must be boolean")
    if sample["track_counts"] != "on" or sample["stats_fetch_consistency"] != "snapshot":
        raise ValueError("collector requires track_counts on and snapshot consistency")
    observed, captured = timestamp(sample["snapshot_at"]), timestamp(sample["sampled_at"])
    if captured < observed or observed < timestamp(sample["postmaster_start"]):
        raise ValueError("inconsistent sample timestamps")
    if seconds_between(sample["snapshot_at"], sample["sampled_at"]) > MAX_CAPTURE_LAG:
        raise ValueError("statistics snapshot too old at capture")
    if sample["stats_reset"] is not None and timestamp(sample["stats_reset"]) > observed:
        raise ValueError("reset marker is after statistics snapshot")
    counters = sample["counters"]
    if not isinstance(counters, dict) or set(counters) != set(COUNTERS):
        raise ValueError("counter field set mismatch")
    for key, value in counters.items():
        integer(value, key)
    gauges = sample["gauges"]
    if not isinstance(gauges, dict) or set(gauges) != {"numbackends"}:
        raise ValueError("gauge field set mismatch")
    integer(gauges["numbackends"], "numbackends", 0, 2**31-1)


def compare(before, after, max_gap_seconds=300):
    validate(before)
    validate(after)
    integer(max_gap_seconds, "max_gap_seconds", 1)
    for field in IDENTITY:
        a, b = before[field], after[field]
        if field in ("postmaster_start", "stats_reset") and a is not None and b is not None:
            a, b = timestamp(a), timestamp(b)
        elif field == "server_addr" and a is not None and b is not None:
            a, b = ipaddress.ip_address(a), ipaddress.ip_address(b)
        if a != b:
            raise ValueError(f"incompatible window: {field} changed")
    seconds = seconds_between(before["snapshot_at"], after["snapshot_at"])
    if seconds <= 0 or seconds > max_gap_seconds:
        raise ValueError("nonpositive/stale interval or excessive gap")
    if timestamp(after["snapshot_at"]) < timestamp(before["sampled_at"]):
        raise ValueError("overlapping snapshot/capture intervals")
    if timestamp(after["sampled_at"]) <= timestamp(before["sampled_at"]):
        raise ValueError("collection time did not advance")
    delta = {}
    for key in COUNTERS:
        value = after["counters"][key] - before["counters"][key]
        if value < 0:
            raise ValueError(f"incompatible window: {key} decreased")
        delta[key] = value
    accesses = delta["blks_read"] + delta["blks_hit"]
    with localcontext() as ctx:
        ctx.prec = 40
        return dict(valid=True, schema_version=2, source_id=after["source_id"],
                    database=after["database_name"], database_oid=after["database_oid"],
                    snapshot_start=timestamp(before["snapshot_at"]).isoformat(),
                    snapshot_end=timestamp(after["snapshot_at"]).isoformat(),
                    snapshot_elapsed_seconds=str(seconds),
                    reset_marker_status=("present" if after["stats_reset"] is not None else "not recorded"),
                    stats_reset=after["stats_reset"], deltas=delta,
                    rates_per_second={key: str(Decimal(value) / seconds) for key, value in delta.items()},
                    interval_buffer_hit_ratio=(str(Decimal(delta["blks_hit"]) / accesses) if accesses else None),
                    numbackends_points={"before": before["gauges"]["numbackends"],
                                        "after": after["gauges"]["numbackends"]},
                    limitation=("Compatible observed markers, not proof of continuity or complete tracking. "
                                "Published database counters; not logical request SLIs or physical disk I/O."))


def reject_constant(value):
    raise ValueError(f"nonfinite JSON constant: {value}")


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key: {k}")
        obj[k] = v
    return obj


def parse_sample(text):
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("sample exceeds size limit")
    return json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_object)


def read_sample(path):
    with Path(path).open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("sample exceeds size limit")
    return parse_sample(data.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--max-gap-seconds", type=int, default=300)
    args = parser.parse_args()
    try:
        result = compare(read_sample(args.before), read_sample(args.after), args.max_gap_seconds)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        print(json.dumps({"valid": False, "reason": str(exc)}))
        raise SystemExit(2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
