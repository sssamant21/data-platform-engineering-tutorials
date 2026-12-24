"""Check a redacted HA/DR worksheet offline. No database or infrastructure access."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

GATES = {
    "backup": (15, ("manifest", "wal_chain")),
    "pitr": (20, ("isolated", "named_target", "orders_checked", "late_order_reviewed")),
    "fencing": (20, ("independent_fence", "single_writer")),
    "failover": (15, ("candidate_review", "approval", "promotion", "application_probe")),
    "rejoin": (10, ("branch_verified", "streaming", "probe_replayed")),
    "objectives": (10, ("ha_ledger", "pitr_ledger", "ha_service", "pitr_service")),
    "operations": (10, ("alerts", "runbooks", "audit_review")),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate field")
    return obj


def utc(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
            "Use UTC timestamps with whole seconds")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def evaluate(data):
    require(data["kind"] in ("tabletop", "live"), "Unknown exercise type")
    require(isinstance(data["run"], str) and data["run"].strip(), "Missing exercise ID")
    checks = data["checks"]
    expected = {field for weight, fields in GATES.values() for field in fields}
    require(isinstance(checks, dict) and set(checks) == expected, "Incomplete or unexpected check set")
    failed, pending, measurements = set(), set(), {}
    for gate, (_, fields) in GATES.items():
        for field in fields:
            row = checks[field]
            require(row["result"] in ("pass", "fail", "pending"), "Unknown check result")
            if row["result"] == "pending":
                pending.add(gate)
                continue
            require(isinstance(row["ref"], str) and row["ref"].strip(), "Missing evidence reference")
            if row["result"] == "fail":
                failed.add(gate)
    for scenario in ("ha", "pitr"):
        record = data[scenario]
        for metric in ("rpo", "rto"):
            limit = record[metric + "_limit_s"]
            require(type(limit) is int and limit >= 0, "Expected nonnegative integer seconds")
        start = utc(record["disruption"])
        detected = utc(record["detected"])
        require(start <= detected, "Detection precedes disruption")
        if scenario == "ha":
            fence, promote = record["fenced"], record["promoted"]
            if fence is None or promote is None:
                pending.add("fencing")
            if fence is not None:
                require(detected <= utc(fence), "Fence precedes detection")
            if promote is not None and (fence is None or utc(fence) >= utc(promote)):
                failed.add("fencing")
        for metric, end_field in (("rpo", "recovered_through"), ("rto", "reopened")):
            key = scenario + "_" + metric + "_s"
            if record[end_field] is None:
                measurements[key] = None
                pending.add("objectives")
                continue
            stamp = utc(record[end_field])
            if metric == "rpo":
                require(stamp <= start, "Recovery reference exceeds disruption")
                seconds = int((start-stamp).total_seconds())
            else:
                require(stamp >= detected, "Service reopened before detection")
                if scenario == "ha":
                    require(promote is not None and stamp >= utc(promote), "Invalid reopening sequence")
                seconds = int((stamp-start).total_seconds())
            measurements[key] = seconds
            if seconds > record[metric + "_limit_s"]:
                failed.add("objectives")
    if data["kind"] != "live":
        pending.update(GATES)
    pending -= failed
    points = sum(weight for name, (weight, _) in GATES.items() if name not in failed | pending)
    return {"run": data["run"], "kind": data["kind"], "measurements": measurements,
            "failed": sorted(failed), "pending": sorted(pending), "points": points,
            "status": "FAIL" if failed else "PENDING" if pending else "REVIEW_REQUIRED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worksheet", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.worksheet.read_bytes(), object_pairs_hook=unique))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        print(f"Invalid worksheet: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "REVIEW_REQUIRED" else 1


if __name__ == "__main__":
    sys.exit(main())
