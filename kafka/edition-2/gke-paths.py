"""Offline GKE client-path exercise. No DNS, network or cloud operations."""
from itertools import product

ZONES = ("A", "B", "C")
BROKERS = (0, 1, 2)
PATHS = tuple(product(ZONES, BROKERS))
HEALTHY = dict.fromkeys(PATHS, "ok")
INCIDENT = HEALTHY | {("A", 1): "tcp"}


def endpoint_ips(vcpus, existing_brokers=0):
    """Managed Kafka only. Estimate usable endpoint IPs per connected subnet."""
    if type(vcpus) is not int or vcpus < 3:
        raise ValueError("Use at least three whole vCPUs for this exercise")
    if type(existing_brokers) is not int or (existing_brokers != 0 and existing_brokers < 3):
        raise ValueError("Use zero for creation or at least three observed brokers")
    return 1 + max(3, (vcpus + 14) // 15, existing_brokers)


def impact(paths, leaders):
    """Assume leader fetches and each client examines all partitions."""
    if (not isinstance(paths, dict) or set(paths) != set(PATHS) or
            any(type(b) is not int for _, b in paths) or
            any(v not in ("ok", "dns", "tcp", "tls") for v in paths.values())):
        raise ValueError("incomplete or unknown path evidence")
    if (not isinstance(leaders, dict) or set(leaders) != set(range(12)) or
            any(type(p) is not int for p in leaders) or
            any(type(b) is not int or b not in BROKERS for b in leaders.values())):
        raise ValueError("incomplete or unknown leaders")
    return {zone: [p for p in range(12) if paths[zone, leaders[p]] != "ok"]
            for zone in ZONES}


def tests():
    leaders = {p: p % 3 for p in range(12)}
    count = 0
    for states in product(("ok", "tcp"), repeat=9):
        paths = dict(zip(PATHS, states, strict=True))
        result = impact(paths, leaders)
        for i, zone in enumerate(ZONES):
            expected = set()
            for broker in BROKERS:
                if states[3 * i + broker] == "tcp":
                    expected.update(range(broker, 12, 3))
            if set(result[zone]) != expected:
                raise AssertionError((states, zone))
        count += 1
    invalid = [
        ({}, leaders), (HEALTHY | {("A", 1): None}, leaders),
        (HEALTHY | {("D", 0): "ok"}, leaders), (HEALTHY, {}),
        (HEALTHY, leaders | {4: 3}), (HEALTHY, leaders | {4: True}),
    ]
    for paths, assignment in invalid:
        try:
            impact(paths, assignment)
        except ValueError:
            continue
        raise AssertionError("invalid evidence accepted")
    print(f"PASS {count} path combinations and {len(invalid)} invalid inputs")


if __name__ == "__main__":
    tests()
    # Initially broker 1 holds followers only. Only partition 4 moves.
    before = {p: p % 2 * 2 for p in range(12)}
    after = before | {4: 1}
    for name, paths, leaders in [
        ("before", INCIDENT, before),
        ("after", INCIDENT, after),
        ("repaired", HEALTHY, after),
    ]:
        print(name, impact(paths, leaders))
