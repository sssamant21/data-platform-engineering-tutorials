"""Evaluate a synthetic recovery timeline. All times are seconds from outage."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIEF = json.loads((HERE / "order-brief.json").read_text())
STEPS = ("detected", "fenced", "candidate_ready", "reconciled",
         "canary_visible", "traffic_restored", "service_verified")


def evaluate(run):
    boundaries = run["complete_through"]
    if set(boundaries) != {str(i) for i in range(BRIEF["partitions"])}:
        raise ValueError("expected every partition exactly once")
    if set(run["timeline"]) != set(STEPS):
        raise ValueError("unexpected or omitted step; use null for missing evidence")
    times = [run["timeline"][k] for k in STEPS]
    previous = 0
    missing = []
    for step, time in zip(STEPS, times):
        if time is None:
            missing.append(step)
        elif type(time) is not int or time < previous:
            raise ValueError("invalid milestone time or unsafe sequence")
        else:
            previous = time
    for part, boundary in boundaries.items():
        if boundary is None:
            missing.append("partition " + part)
        elif type(boundary) is not int or boundary > 0:
            raise ValueError("expected nonpositive recovery boundary")
    known = None not in boundaries.values()
    oldest = min(boundaries.values()) if known else None
    exposure = -oldest if known else None
    elapsed = times[-1] if not missing else None
    reasons = ["unverified " + item for item in missing]
    if exposure is not None and exposure > BRIEF["rpo_seconds"]:
        reasons.append("RPO exceeded")
    if times[-1] is not None and times[-1] > BRIEF["rto_seconds"]:
        reasons.append("RTO exceeded")
    return dict(exposure_s=exposure, verified_restore_s=elapsed,
                limiting_partitions=sorted(int(p) for p, t in boundaries.items()
                                           if known and t == oldest),
                decision="HOLD" if reasons else "PASS", reasons=reasons)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate evidence key")
    return dict(pairs)


if __name__ == "__main__":
    runs = json.loads((HERE / "orders-recovery.json").read_text(), object_pairs_hook=unique)
    for name, run in runs.items():
        print(name, json.dumps(evaluate(run)))
