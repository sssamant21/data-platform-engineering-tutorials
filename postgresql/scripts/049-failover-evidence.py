"""Offline consistency checks for a completed, direct two-node tabletop only."""
import argparse
import json
from pathlib import Path
import re
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "Duplicate evidence field")
    return data


def lsn(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9A-F]{1,8}/[0-9A-F]{1,8}", value),
            "Invalid WAL position")
    hi, lo = value.split("/")
    result = (int(hi, 16) << 32) + int(lo, 16)
    require(result > 0, "Unknown WAL position")
    return result


def validate(report):
    require(report["exercise"] == "synthetic-049", "Only synthetic evidence is accepted")
    old, new, system = report["former"], report["candidate"], report["system_id"]
    require(all(isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_-]+", x) for x in (old, new))
            and old != new, "Distinct nodes required")
    require(isinstance(system, str) and re.fullmatch(r"[1-9][0-9]*", system), "Invalid system ID")
    require(report["fence_confirmed"] is True and report["decision_recorded"] is True,
            "Missing fence or decision evidence")
    before, after, joined = report["before"], report["after"], report["rejoined"]
    for record, node, recovery in ((before,new,True),(after,new,False),(joined,old,True)):
        require(record["node"] == node and record["system_id"] == system
                and record["recovery"] is recovery, "Role, identity or cluster mismatch")
    parent, child = report["old_timeline"], after["timeline"]
    for value in (parent, child, before["timeline"], joined["timeline"], after["parent"]):
        require(type(value) is int and 0 < value < 2**32, "Invalid timeline")
    require(before["timeline"] == parent == after["parent"] and child > parent
            and joined["timeline"] == child, "Timeline mismatch")
    require(before["pause"] == "not paused" and before["good_marker"] is True,
            "Candidate replay or marker missing")
    replay = lsn(before["replay_lsn"])
    if report["mode"] == "planned":
        require(replay >= lsn(report["reference_lsn"]), "Candidate behind drained writer boundary")
    else:
        require(report["mode"] == "unplanned" and report["reference_lsn"] is None
                and report["unknown_loss_accepted"] is True, "Unresolved loss decision")
    require(after["writers"] == [new] and after["write_probe"] is True, "Writer proof missing")
    boundary = lsn(after["probe_flush_lsn"])
    require(replay <= lsn(after["fork_lsn"]) < boundary, "Inconsistent branch point")
    require(joined["upstream"] == new and joined["receiver"] == "streaming"
            and joined["pause"] == "not paused", "Rejoin path incorrect")
    require(lsn(joined["replay_lsn"]) >= boundary and joined["probe_visible"] is True,
            "Rejoined standby has not demonstrated the probe")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        validate(json.loads(args.report.read_bytes(), object_pairs_hook=unique))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Review failed: {exc}", file=sys.stderr)
        sys.exit(1)
    print("Synthetic records agree. No live checks, promotion authorization or RPO proof.")
