"""Offline AKS placement exercise. These sets are synthetic observations."""
from dataclasses import dataclass, replace
from itertools import product

ZONES = frozenset("ABC")


@dataclass(frozen=True)
class Plan:
    # Each set contains zones that pass one independent test for broker 1.
    healthy: frozenset = ZONES
    capacity: frozenset = frozenset("AC")
    scheduling: frozenset = frozenset("B")
    volume: frozenset = frozenset("B")
    detached: bool = True
    client_path: bool = True
    reachable: frozenset | None = ZONES


def eligible(p):
    filters = (p.healthy, p.capacity, p.scheduling, p.volume)
    if any(not isinstance(z, frozenset) or not z <= ZONES for z in filters):
        return None
    return ZONES.intersection(*filters)


def inspect(p):
    candidates = eligible(p)
    if candidates is None or type(p.detached) is not bool or type(p.client_path) is not bool:
        return "UNKNOWN evidence"
    if not candidates:
        return "HOLD placement"
    if not p.detached:
        return "HOLD attachment"
    if not isinstance(p.reachable, frozenset) or not p.reachable <= ZONES:
        return "UNKNOWN evidence"
    candidates = candidates & p.reachable
    if not p.client_path or not candidates:
        return "HOLD listener"
    return "CANDIDATE " + ",".join(sorted(candidates))


def tests():
    # Hold healthy zones constant. Enumerate every subset for the other filters.
    subsets = [frozenset(z for i, z in enumerate("ABC") if mask & (1 << i))
               for mask in range(8)]
    count = 0
    for capacity, scheduling, volume in product(subsets, repeat=3):
        plan = Plan(capacity=capacity, scheduling=scheduling, volume=volume)
        expected = {z for z in "ABC" if z in capacity and z in scheduling and z in volume}
        if eligible(plan) != expected:
            raise AssertionError(plan)
        count += 1
    print(f"PASS {count} placement combinations")


if __name__ == "__main__":
    tests()
    ready = Plan(capacity=ZONES)
    outage = replace(ready, healthy=frozenset("AC"))
    zrs = replace(outage, volume=ZONES)
    cases = [
        (Plan(), "HOLD placement"),
        (ready, "CANDIDATE B"),
        (outage, "HOLD placement"),
        (zrs, "HOLD placement"),
        (replace(zrs, scheduling=ZONES), "CANDIDATE A,C"),
        (replace(ready, detached=False), "HOLD attachment"),
        (replace(ready, client_path=False), "HOLD listener"),
        (replace(ready, volume=None), "UNKNOWN evidence"),
        (replace(ready, volume=frozenset("D")), "UNKNOWN evidence"),
    ]
    for label, (plan, expected) in zip("ABCDEFGHI", cases, strict=True):
        actual = inspect(plan)
        if actual != expected:
            raise AssertionError((label, actual, expected))
        print(label, actual)
