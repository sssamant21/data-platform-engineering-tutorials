"""Offline review of synthetic evidence. No cloud calls or resource changes."""
from itertools import product

ZONES = frozenset("ABC")
HEALTHY = dict.fromkeys(range(12), ZONES)
DEGRADED = HEALTHY | {4: frozenset("AB")}
# Short labels for the exact resources in this fictional change record.
TEMP = {"lab-cluster", "replay-job", "test-grant"}
SHARED = {"shared-vpc", "shared-subnet"}


def at_risk(snapshot, lost):
    """One replica per zone. Assume no further ISR changes during the loss."""
    if (lost not in ZONES or not isinstance(snapshot, dict)
            or any(type(p) is not int for p in snapshot) or set(snapshot) != set(HEALTHY)):
        raise ValueError("check zone or partition inventory")
    if any(not isinstance(s, frozenset) or not s <= ZONES for s in snapshot.values()):
        raise ValueError("check ISR evidence")
    return sorted(p for p, isr in snapshot.items() if len(isr - {lost}) < 2)


def cleanup(after, complete, operation):
    """Assume a scoped, fresh inventory of the five tracked resources."""
    if (complete is not True or not isinstance(after, (set, frozenset))
            or not after <= SHARED | TEMP):
        return "UNKNOWN inventory"
    if SHARED - after:
        return "ESCALATE shared resource missing"
    if operation != "succeeded":
        return "HOLD operation"
    remaining = sorted(after & TEMP)
    if remaining:
        return "HOLD remaining " + ",".join(remaining)
    return "REVIEW evidence"


if __name__ == "__main__":
    for lost in sorted(ZONES):
        before = at_risk(DEGRADED, lost)
        after = at_risk(HEALTHY, lost)
        if before != ([4] if lost in "AB" else []) or after:
            raise AssertionError(lost)
        print(f"loss {lost}: before={before} restored={after}")

    count = 0
    for p, mask, lost in product(range(12), range(8), sorted(ZONES)):
        isr = frozenset(z for i, z in enumerate("ABC") if mask & (1 << i))
        result = at_risk(HEALTHY | {p: isr}, lost)
        # With exactly three zones, both other replicas must be in sync.
        expected = [] if all(z in isr for z in ZONES if z != lost) else [p]
        if result != expected:
            raise AssertionError((p, isr, lost))
        count += 1

    cases = [
        (None, False, "succeeded", "UNKNOWN inventory"),
        (SHARED, True, "pending", "HOLD operation"),
        (SHARED | {"test-grant"}, True, "succeeded", "HOLD remaining test-grant"),
        ({"shared-vpc"}, True, "succeeded", "ESCALATE shared resource missing"),
        (SHARED, True, "succeeded", "REVIEW evidence"),
    ]
    for inventory, complete, status, expected in cases:
        result = cleanup(inventory, complete, status)
        if result != expected:
            raise AssertionError(result)
        print(result)
    print(f"PASS {count} zone combinations and {len(cases)} cleanup scenarios")
