"""Check a synthetic evidence register. No Kafka or storage access."""
import csv
import sys
from pathlib import Path

COPIES = ("orders", "orders-dlq", "worker-logs", "order-index", "index-backup")
FIELDS = ["copy", "owner", "access", "disposal", "evidence"]


def review(rows):
    by_copy = {}
    for row in rows:
        if set(row) != set(FIELDS) or any(v is None for v in row.values()):
            raise ValueError("Invalid columns")
        name = row["copy"]
        if name not in COPIES or name in by_copy:
            raise ValueError("Unknown or duplicate copy")
        by_copy[name] = row
    issues = []
    for name in COPIES:
        if name not in by_copy:
            issues.append(f"{name}: missing row")
            continue
        row = by_copy[name]
        gaps = []
        if not row["owner"].strip():
            gaps.append("owner")
        for field in ("access", "disposal"):
            if row[field] != "verified":
                gaps.append(field)
        if not row["evidence"].strip():
            gaps.append("evidence")
        if gaps:
            issues.append(f"{name}: " + ", ".join(gaps))
    return issues


def main():
    try:
        with Path(__file__).with_name("copy-register.csv").open(
                encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if reader.fieldnames != FIELDS:
                raise ValueError("Unexpected header")
            issues = review(reader)
    except (ValueError, OSError, csv.Error):
        print("HOLD: unreadable or invalid register")
        return 2
    if issues:
        print(*issues, sep="\n")
        print(f"HOLD: {len(issues)} copies need review")
        return 1
    print("Register complete. Inspect source evidence before sign-off.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
