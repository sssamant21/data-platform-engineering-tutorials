"""Check the structure of a sanitized worksheet. Human review remains mandatory."""
import argparse
import json
from pathlib import Path

GROUPS = {
    "identity": "metadata reader_dml writer_dml denied_ddl defaults membership ownership",
    "connection": "network scram tls_positive wrong_host wrong_ca plaintext unauthorized_source hba_order monitoring replication",
    "isolation": "tenant_a tenant_b foreign_writes unmapped pool_reuse pool_after_error",
    "audit": "failed_login role_events ddl_events delivery alert_approved alert_unapproved retention integrity",
    "operations": "admin_path restore fresh_retest cleanup runbook risk_review",
}
CHECKS = [item for group in GROUPS.values() for item in group.split()]


def template():
    return dict(system_id="", database="ch055_lab", run="", reviewer="", risks="pending",
                checks={key: dict(status="pending", evidence="", owner="") for key in CHECKS})


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def filled(value):
    return isinstance(value, str) and value.strip().lower() not in {
        "", "-", "pending", "unknown", "none", "n/a", "tbd", "todo"}


def review(data, expected, run):
    if not isinstance(data, dict) or data.keys() != template().keys():
        raise ValueError("Unexpected worksheet fields")
    if not (isinstance(expected, str) and expected.isascii() and expected.isdecimal()
            and 0 < int(expected) < 2**63 and data["system_id"] == expected
            and data["database"] == "ch055_lab" and filled(run) and data["run"] == run
            and filled(data["reviewer"]) and data["risks"] == "clear"):
        raise ValueError("Verify target, run, reviewer and risk disposition")
    rows = data["checks"]
    if not isinstance(rows, dict) or set(rows) != set(CHECKS):
        raise ValueError("Missing or unexpected checks")
    blocked = [key for key, row in rows.items() if not isinstance(row, dict)
               or set(row) != {"status", "evidence", "owner"} or row["status"] != "pass"
               or not filled(row["owner"]) or not filled(row["evidence"])]
    if blocked:
        raise ValueError("Review incomplete for " + ", ".join(blocked))
    return "Worksheet complete for human review. Evidence authenticity and outcomes unverified."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", action="store_true")
    parser.add_argument("--system-id")
    parser.add_argument("--run")
    parser.add_argument("worksheet", nargs="?", type=Path)
    args = parser.parse_args()
    if args.template:
        if args.worksheet or args.system_id or args.run:
            parser.error("Use --template alone")
        print(json.dumps(template(), indent=2))
    else:
        if not (args.worksheet and args.system_id and args.run):
            parser.error("Supply worksheet, --system-id and --run")
        try:
            print(review(json.loads(args.worksheet.read_text(encoding="utf-8"),
                                    object_pairs_hook=unique), args.system_id, args.run))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
