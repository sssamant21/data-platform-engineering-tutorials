"""Offline, retrospective MSK exercise. No network or failover commands."""
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from itertools import product

OUTAGE = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
RPO = 60
RTO = 900
PARTITIONS = set(range(12))
EXPECTED = ("ord-71", "ord-72", "ord-73")


@dataclass(frozen=True)
class Drill:
    through: dict  # partition -> UTC time through which the audit is complete
    restored: datetime | None
    fenced: bool = True
    target_ready: bool = True
    group_verified: bool = True
    sink: tuple = EXPECTED
    mapping_verified: bool | None = True  # Synthetic baseline after identity checks


def assess(d):
    if d.fenced is not True:
        return "HOLD writer control"
    if d.target_ready is not True or d.group_verified is not True:
        return "HOLD target or group"
    if d.mapping_verified is not True:
        return "HOLD offset mapping"
    if (not isinstance(d.through, dict) or any(type(p) is not int for p in d.through)
            or set(d.through) != PARTITIONS):
        return "UNKNOWN coverage"
    times = list(d.through.values()) + [d.restored]
    if any(not isinstance(t, datetime) or t.utcoffset() is None for t in times):
        return "UNKNOWN time"
    if max(d.through.values()) > OUTAGE or d.restored < OUTAGE:
        return "UNKNOWN timeline"
    if (not isinstance(d.sink, (tuple, list)) or any(type(x) is not str for x in d.sink)
            or Counter(d.sink) != Counter(EXPECTED)):
        return "HOLD reconciliation"
    exposure = (OUTAGE - min(d.through.values())).total_seconds()
    elapsed = (d.restored - OUTAGE).total_seconds()
    misses = []
    if exposure > RPO:
        misses.append("RPO")
    if elapsed > RTO:
        misses.append("RTO")
    return "MISS " + "+".join(misses) if misses else "PASS sample"


def sample(gap=45, recovery=780):
    if any(type(x) is not int for x in (gap, recovery)):
        raise ValueError("Supply whole seconds")
    evidence = dict.fromkeys(PARTITIONS, OUTAGE)
    evidence[4] = OUTAGE - timedelta(seconds=gap)
    return Drill(evidence, OUTAGE + timedelta(seconds=recovery))


if __name__ == "__main__":
    base = sample()
    cases = [
        (base, "PASS sample"),
        (replace(base, fenced=False), "HOLD writer control"),
        (replace(base, target_ready=False), "HOLD target or group"),
        (replace(base, group_verified=False), "HOLD target or group"),
        (replace(base, through={0: OUTAGE}), "UNKNOWN coverage"),
        (replace(base, restored=None), "UNKNOWN time"),
        (sample(-1), "UNKNOWN timeline"),
        (sample(45, -1), "UNKNOWN timeline"),
        (replace(base, sink=("ord-71", "ord-71", "ord-73")), "HOLD reconciliation"),
        (sample(75), "MISS RPO"),
        (sample(45, 901), "MISS RTO"),
        (sample(75, 901), "MISS RPO+RTO"),
    ]
    for label, (case, expected) in zip("ABCDEFGHIJKL", cases, strict=True):
        result = assess(case)
        if result != expected:
            raise AssertionError((label, result, expected))
        print(label, result)
    for gap, recovery in product((59, 60, 61), (899, 900, 901)):
        expected = { (False, False): "PASS sample", (True, False): "MISS RPO",
                     (False, True): "MISS RTO", (True, True): "MISS RPO+RTO" }
        if assess(sample(gap, recovery)) != expected[gap == 61, recovery == 901]:
            raise AssertionError((gap, recovery))
    print("PASS 12 scenarios and 9 boundary checks")
