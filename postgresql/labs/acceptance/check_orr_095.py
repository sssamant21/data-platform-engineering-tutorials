"""Check the Chapter 095 scorecard format. Never authorizes a release."""
import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path

FIELDS = ("gate_id,domain,mandatory,expected,evidence,result,owner,reviewer,"
          "collected_utc,expires_utc,scope_revision").split(",")
GATES = {f"ORR{i:02}" for i in range(1, 20)}


def utc(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("Use explicit UTC")
    return stamp


def blockers(stream, review_utc, revision):
    review = utc(review_utc)
    if not revision.strip():
        raise ValueError("Missing scope revision")
    reader = csv.DictReader(stream, strict=True)
    if reader.fieldnames != FIELDS:
        return ["Unexpected scorecard header"]
    seen = set()
    problems = []
    for number, raw in enumerate(reader, 2):
        if None in raw or None in raw.values():
            problems.append(f"Row {number} has the wrong width")
            continue
        row = {k: v.strip() for k, v in raw.items()}
        gate = row["gate_id"]
        if gate not in GATES or gate in seen:
            problems.append(f"Row {number} has an unknown or duplicate gate")
            continue
        seen.add(gate)
        if row["mandatory"] != "yes" or row["result"] != "PASS":
            problems.append(f"{gate} lacks a mandatory pass")
            continue
        if not all(row.values()) or row["scope_revision"] != revision:
            problems.append(f"{gate} incomplete or wrong scope")
        if row["owner"].casefold() == row["reviewer"].casefold():
            problems.append(f"{gate} self-review")
        try:
            if not utc(row["collected_utc"]) <= review < utc(row["expires_utc"]):
                problems.append(f"{gate} evidence outside validity window")
        except ValueError:
            problems.append(f"{gate} invalid UTC timestamp")
    return problems + [f"{g} missing" for g in sorted(GATES - seen)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scorecard", type=Path)
    parser.add_argument("review_utc")
    parser.add_argument("revision")
    args = parser.parse_args()
    with args.scorecard.open(encoding="utf-8-sig", newline="") as source:
        issues = blockers(source, args.review_utc, args.revision)
    if issues:
        print(*issues, sep="\n")
        raise SystemExit(1)
    print("Structure checks passed. Evidence, risks and signoff require human review.")
