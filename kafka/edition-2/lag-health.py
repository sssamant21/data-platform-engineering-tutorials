"""Evaluate one offline Chapter 091 request. No Kafka connection."""
import csv
import sys
from pathlib import Path

HEADER = "case,cluster_id,age_seconds,elapsed_seconds,action,partition,current_offset,log_end_offset,group_id,topic"
DATA = Path(__file__).with_name("lag-review-cases.csv")


def number(value):
    if not value or not value.isascii() or not value.isdecimal():
        raise ValueError("expected unsigned decimal integer")
    parsed = int(value)
    if parsed > 2**63 - 1:
        raise ValueError("outside signed 64-bit range")
    return parsed


def evaluate(case):
    with DATA.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != HEADER.split(","):
            return "UNKNOWN schema", 2
        rows = [row for row in reader if row["case"] == case]
    if not rows:
        return "UNKNOWN case", 2
    if any(r["action"] != "report" for r in rows):
        return "BLOCKED action", 3
    if any(r["cluster_id"] != "lab-7" for r in rows):
        return "UNKNOWN cluster", 2
    if any(None in r or None in r.values() for r in rows):
        return "UNKNOWN schema", 2
    if any(r["group_id"] != "orders-dashboard" or r["topic"] != "orders" for r in rows):
        return "UNKNOWN resource", 2
    if len({(r["age_seconds"], r["elapsed_seconds"]) for r in rows}) != 1:
        return "UNKNOWN timing", 2
    for r in rows:
        if number(r["elapsed_seconds"]) >= 5:
            return "UNKNOWN deadline", 2
        if number(r["age_seconds"]) > 60:
            return "UNKNOWN stale", 2
    if sorted(r["partition"] for r in rows) != ["0", "1"]:
        return "UNKNOWN partitions", 2
    lag = {}
    for r in rows:
        current = number(r["current_offset"])
        end = number(r["log_end_offset"])
        if current > end:
            return "UNKNOWN offsets", 2
        lag[r["partition"]] = end - current
    peak = max(lag.values())
    detail = f"p0={lag['0']} p1={lag['1']} max={peak}"
    if peak >= 100:
        return f"REVIEW {detail}", 1
    return f"OK {detail}", 0


if __name__ == "__main__":
    try:
        message, code = evaluate(sys.argv[1]) if len(sys.argv) == 2 else ("UNKNOWN usage", 2)
    except (OSError, ValueError, csv.Error):
        message, code = "UNKNOWN input", 2
    print(message)
    sys.exit(code)
