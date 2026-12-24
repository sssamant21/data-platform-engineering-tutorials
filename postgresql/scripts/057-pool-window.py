"""Summarize two cumulative SHOW STATS samples from one database on one instance."""
import argparse
import json
from pathlib import Path

KEYS = ("total_xact_count", "total_xact_time", "total_server_assignment_count", "total_wait_time")


def summarize(before, after):
    for row in (before, after):
        if not isinstance(row, dict):
            raise ValueError("Expected a sample object")
        for name in ("instance", "generation", "database"):
            if not isinstance(row.get(name), str) or not row[name].strip():
                raise ValueError("Missing sample identity")
        for field in ("time_ms", *KEYS):
            if type(row.get(field)) is not int or row[field] < 0:
                raise ValueError("Expected nonnegative integer " + field)
    if any(before[k] != after[k] for k in ("instance", "generation", "database")):
        raise ValueError("Different pooler, restart generation or database")
    elapsed = after["time_ms"] - before["time_ms"]
    if elapsed <= 0:
        raise ValueError("Nonpositive sample interval")
    count, duration, assignments, wait = [after[k] - before[k] for k in KEYS]
    if min(count, duration, assignments, wait) < 0:
        raise ValueError("Counter decrease or reset")
    if (not count and duration) or (not assignments and wait):
        raise ValueError("Timing change without matching events")
    return dict(transactions_per_second=count * 1000 / elapsed,
                mean_transaction_ms=duration / count / 1000 if count else None,
                mean_wait_per_assignment_ms=wait / assignments / 1000 if assignments else None,
                completed_transaction_seconds_per_second=duration / (elapsed * 1000))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    args = parser.parse_args()
    try:
        pair = json.loads(args.samples.read_text(encoding="utf-8"))
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected exactly two samples")
        print(json.dumps(summarize(*pair), indent=2))
    except (ValueError, OSError, OverflowError) as exc:
        parser.error(str(exc))
