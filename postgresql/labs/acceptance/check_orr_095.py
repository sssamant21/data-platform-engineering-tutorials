"""Check the Chapter 095 scorecard format. Never authorizes a release."""
import argparse
import csv
import re
from datetime import datetime
from pathlib import Path

FIELDS = ("gate_id,domain,mandatory,expected,evidence,result,owner,reviewer,"
          "collected_utc,expires_utc,scope_revision").split(",")
GATES = {f"ORR{i:02}" for i in range(1, 20)}


def utc(value):
    """Require a complete UTC instant without rounding or truncation."""
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
            r"(?:\.[0-9]{1,6})?(?:Z|\+00:00)", value):
        raise ValueError("Expected UTC timestamp with seconds and Z or +00:00")
    # Python 3.10 accepts three or six fractional digits. Pad to six.
    body = value.removesuffix("Z").removesuffix("+00:00")
    whole, _, fraction = body.partition(".")
    return datetime.fromisoformat(whole + "." + fraction.ljust(6, "0") + "+00:00")


TEMPLATE = Path(__file__).with_name("095-enterprise-readiness-scorecard.csv")
PLACEHOLDERS = {"", "-", "unknown", "tbd", "pending", "n/a", "none", "not verified"}


def definitions():
    with TEMPLATE.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        rows = list(reader)
    if (reader.fieldnames != FIELDS or len(rows) != len(GATES)
            or {row["gate_id"] for row in rows} != GATES
            or any(None in r or None in r.values() or r["mandatory"] != "yes"
                   or not r["domain"].strip() or not r["expected"].strip() for r in rows)):
        raise ValueError("Invalid reference scorecard")
    return {r["gate_id"]: (r["domain"], r["expected"]) for r in rows}


def blockers(stream, review_utc, revision):
    reference = definitions()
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
        if (row["domain"], row["expected"]) != reference[gate]:
            problems.append(f"{gate} changed control definition")
        if (any(v.casefold() in PLACEHOLDERS for v in row.values())
                or row["scope_revision"] != revision):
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
