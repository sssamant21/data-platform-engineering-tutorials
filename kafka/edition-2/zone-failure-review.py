"""Chapter 073. Offline placement checks for a fixed three-zone example."""
from dataclasses import dataclass

ZONES = ("A", "B", "C")
BROKERS = {10: "A", 11: "A", 20: "B", 21: "B", 30: "C", 31: "C"}


@dataclass(frozen=True)
class Layout:
    voters: tuple
    replicas: tuple
    resolvers: tuple


ORIGINAL = Layout(("A", "A", "C"),
                  ((10, 20, 30), (11, 10, 31), (21, 31, 11)), ("B",))
REVISED = Layout(("A", "B", "C"),
                 ((10, 20, 30), (11, 20, 31), (21, 31, 11)), ("B", "C"))


def assess(layout, lost, demand=72, stale=()):
    """Return surviving votes, in-sync counts, DNS path and capacity margin."""
    if not isinstance(lost, (tuple, list)) or not set(lost) <= set(ZONES):
        raise ValueError("Unknown zone")
    if len(layout.voters) != 3 or not layout.resolvers:
        raise ValueError("Check voter and resolver inventory")
    if not set(layout.voters + layout.resolvers) <= set(ZONES):
        raise ValueError("Unknown placement")
    if len(layout.replicas) != 3:
        raise ValueError("Expected three partitions")
    for row in layout.replicas:
        if len(row) != 3 or len(set(row)) != 3 or not set(row) <= set(BROKERS):
            raise ValueError("Expected three distinct known brokers per partition")
    if type(demand) is not int or demand < 0:
        raise ValueError("Use nonnegative integer demand")
    stale = set(stale)
    if not stale <= {(p, b) for p, row in enumerate(layout.replicas) for b in row}:
        raise ValueError("Unknown out-of-sync replica")
    live = set(ZONES) - set(lost)
    votes = sum(z in live for z in layout.voters)
    counts = tuple(sum(BROKERS[b] in live and (p, b) not in stale for b in row)
                   for p, row in enumerate(layout.replicas))
    dns = any(z in live for z in layout.resolvers)
    margin = 40 * len(live) - demand
    return votes, counts, dns, margin


def report(layout, lost, demand=72, stale=()):
    votes, counts, dns, margin = assess(layout, lost, demand, stale)
    issues = ["quorum"] if votes < 2 else []
    issues += [f"p{p}" for p, count in enumerate(counts) if count < 2]
    if not dns:
        issues.append("DNS")
    if margin <= 0:
        issues.append("no headroom")
    return ", ".join(issues) or "checks pass"


if __name__ == "__main__":
    for name, layout in [("original", ORIGINAL), ("revised", REVISED)]:
        for zone in ZONES:
            print(name, zone, "|", report(layout, (zone,)))
    print("peak A |", report(REVISED, ("A",), demand=90))
    print("stale A |", report(REVISED, ("A",), stale=((0, 20),)))
