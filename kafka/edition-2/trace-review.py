"""Check a fixed synthetic correlation fixture. No Kafka or telemetry export."""
import json
import re
import sys
from pathlib import Path

STAGES = ("producer_ack", "process_start", "index_timeout", "retry_pending")
COMMON = {"stage", "second", "event", "partition", "offset", "trace", "span"}
EXTRA = {"process_start": {"link_trace", "link_span"}, "index_timeout": {"parent_span"}}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def valid_id(value, width):
    return (isinstance(value, str) and len(value) == width
            and re.fullmatch("[0-9a-f]+", value) and int(value, 16) != 0)


def review(lines):
    rows = {}
    for line in lines:
        row = json.loads(line, object_pairs_hook=unique)
        if not isinstance(row, dict) or row.get("stage") not in STAGES:
            raise ValueError
        stage = row["stage"]
        if stage in rows or set(row) != COMMON | EXTRA.get(stage, set()):
            raise ValueError
        for key in ("second", "partition", "offset"):
            if type(row[key]) is not int:
                raise ValueError
        if (row["event"], row["partition"], row["offset"]) != ("E02", 0, 101):
            raise ValueError
        if not valid_id(row["trace"], 32) or not valid_id(row["span"], 16):
            raise ValueError
        rows[stage] = row
    if set(rows) != set(STAGES):
        raise ValueError
    p, c, d, r = (rows[k] for k in STAGES)
    times = [rows[k]["second"] for k in STAGES]
    if times != sorted(times) or times[0] < 20 or times[-1] > 120:
        raise ValueError
    if (c["link_trace"], c["link_span"]) != (p["trace"], p["span"]):
        raise ValueError
    if p["trace"] == c["trace"] or c["trace"] != d["trace"] or d["trace"] != r["trace"]:
        raise ValueError
    if d["parent_span"] != c["span"] or r["span"] != c["span"] or d["span"] == c["span"]:
        raise ValueError
    return 120 - 20, 120 - r["second"]


def main():
    try:
        with Path(__file__).with_name("order-trace.jsonl").open(encoding="utf-8") as stream:
            age, gap = review(stream)
    except (OSError, ValueError, RecursionError):
        print("HOLD: check fixture structure, identifiers and links")
        return 1
    print("E02 | producer linked to consumer | index timeout | retry pending at last observation")
    print(f"Event age: {age} s | since last observation: {gap} s")
    print("Destination outcome unknown. Reconcile before replay.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
