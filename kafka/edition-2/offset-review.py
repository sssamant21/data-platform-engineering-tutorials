"""Offline review of the fixed Chapter 062 lab. Never connects to Kafka."""
import argparse
import csv
from pathlib import Path

TOPIC = "orders-lab"
# Earliest retained offset, confirmed group commit, end offset.
SNAPSHOT = {0: (90, 104, 108), 1: (180, 202, 204)}


def parse(lines):
    offsets = {}
    rows = list(csv.reader(lines, strict=True))
    if rows and not rows[-1]:
        rows.pop()  # The CLI can print a newline after the CSV writer's terminator.
    for row in rows:
        if len(row) != 3 or row[0] != TOPIC:
            raise ValueError("Expected single-group topic,partition,offset rows")
        if any(not x.isascii() or not x.isdecimal() for x in row[1:]):
            raise ValueError("Missing or invalid partition or offset")
        part, offset = map(int, row[1:])
        if part in offsets or part not in SNAPSHOT:
            raise ValueError("Duplicate or unexpected partition")
        offsets[part] = offset
    return offsets


def review(original, proposal, state, members):
    if state != "Empty" or type(members) is not int or members != 0:
        raise ValueError("Require a verified Empty group with zero members")
    if original != {p: bounds[1] for p, bounds in SNAPSHOT.items()}:
        raise ValueError("Original offsets differ from the confirmed snapshot")
    if set(proposal) != {0}:
        raise ValueError("Preview must contain only partition 0")
    start, commit, end = SNAPSHOT[0]
    target = proposal[0]
    if not start <= target < commit <= end:
        raise ValueError("Target must be retained and earlier than the original commit")
    if target != 101:
        raise ValueError("Unexpected target for this exercise")
    return commit - target, end - commit, end - target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("proposal", type=Path)
    parser.add_argument("--state", required=True)
    parser.add_argument("--members", type=int, required=True)
    args = parser.parse_args()
    try:
        with args.original.open(encoding="utf-8", newline="") as f:
            original = parse(f)
        with args.proposal.open(encoding="utf-8", newline="") as f:
            proposal = parse(f)
        replay, existing, total = review(original, proposal, args.state, args.members)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(f"P0: replay span {replay} | existing gap {existing} | proposed gap {total}")
    print("P1: unchanged at 202")
    print("Preview matches the exercise. No offsets changed.")


if __name__ == "__main__":
    main()
