"""Audit one synthetic snapshot with dense offsets. No Kafka connection."""
import csv
from pathlib import Path

NOW = 120
# First offset in the exercise, group commit, client position, end.
WINDOWS = {0: (100, 104, 104, 104), 1: (200, 202, 203, 204)}
FIELDS = ["partition", "offset", "event_id", "created_s", "completed_s"]


def audit(rows):
    events, ids = {}, set()
    for row in rows:
        if set(row) != set(FIELDS) or None in row.values():
            raise ValueError("Invalid columns")
        for field in ("partition", "offset", "created_s", "completed_s"):
            value = row[field]
            if field == "completed_s" and value == "":
                continue
            if not (value.isascii() and value.isdecimal()):
                raise ValueError(f"Expected unsigned ASCII digits in {field}")
        p, offset = int(row["partition"]), int(row["offset"])
        event = row["event_id"].strip()
        key = p, offset
        if key in events or not event or event in ids:
            raise ValueError("Duplicate offset or invalid event ID")
        if p not in WINDOWS or not WINDOWS[p][0] <= offset < WINDOWS[p][3]:
            raise ValueError("Outside the exercise window")
        created = int(row["created_s"])
        done = int(row["completed_s"]) if row["completed_s"] else None
        if not 0 <= created <= NOW:
            raise ValueError("Invalid creation time")
        if done is not None and (offset >= WINDOWS[p][2] or not created <= done <= NOW):
            raise ValueError("Inconsistent completion")
        ids.add(event)
        events[key] = created, done

    results = []
    for p, (start, commit, position, end) in WINDOWS.items():
        pending = []
        for offset in range(start, end):
            if (p, offset) not in events:
                raise ValueError("Incomplete ledger")
            created, done = events[p, offset]
            if done is None:
                pending.append((offset, NOW - created))
        first = pending[0][0] if pending else end
        age = max((a for _, a in pending), default=None)
        risk = sum(o < commit for o, _ in pending)
        results.append((p, end-commit, end-position, first, len(pending), age, risk))
    return results


if __name__ == "__main__":
    with Path(__file__).with_name("freshness-events.csv").open(
            encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected header")
        print("partition group_gap client_gap first_unfinished pending oldest_s below_commit")
        for row in audit(reader):
            print(*row)
