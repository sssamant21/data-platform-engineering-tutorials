"""Compare one isolated drill's recorded outcomes with a recovered UUID export."""
import csv
import json
import sys
from uuid import UUID


def read_rows(stream, columns):
    rows = csv.reader(stream, strict=True)
    if next(rows, None) != columns:
        raise ValueError(f"Expected columns {columns}")
    seen = set()
    for row in rows:
        if len(row) != len(columns):
            raise ValueError("Invalid row width")
        key = str(UUID(row[0]))
        if key in seen:
            raise ValueError(f"Duplicate key {key}")
        seen.add(key)
        yield key, row[1:]


def compare(ledger, recovered):
    groups = {"ack": set(), "unknown": set()}
    for key, (status,) in read_rows(ledger, ["id", "outcome"]):
        if status not in groups:
            raise ValueError("Expected ack or unknown")
        groups[status].add(key)
    ack, unknown = groups["ack"], groups["unknown"]
    if not ack:
        raise ValueError("No acknowledged reference writes")
    present = {key for key, _ in read_rows(recovered, ["id"])}
    return dict(missing_ack=sorted(ack - present),
                unknown_present=sorted(unknown & present),
                unknown_absent=sorted(unknown - present),
                unexpected=sorted(present - ack - unknown))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: reconcile_070.py ledger.csv recovered.csv")
    try:
        with open(sys.argv[1], newline="", encoding="utf-8-sig") as ledger, \
             open(sys.argv[2], newline="", encoding="utf-8-sig") as rows:
            result = compare(ledger, rows)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Invalid reconciliation input: {exc}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2))
    sys.exit(1 if any(result.values()) else 0)
