"""Offline Google Cloud Kafka review. No provisioning or network requests."""
from dataclasses import dataclass, replace
from itertools import product


@dataclass(frozen=True)
class Plan:
    vcpus: int = 6
    memory_gib: int = 24
    free_ips: tuple[int, ...] = (6, 5)
    # Synthetic results from the exact workload build.
    producer: str = "pass"
    consumer_restart: str = "pass"
    admin_describe: str = "pass"
    broker_jmx_required: bool = False
    replacement_alert: str = "pass"


def initial_brokers(vcpus):
    return max(3, (vcpus + 14) // 15)


def review(p):
    if (type(p.vcpus) is not int or p.vcpus < 3
            or type(p.memory_gib) is not int
            or not p.vcpus <= p.memory_gib <= 8 * p.vcpus):
        return "HOLD capacity"
    if (not isinstance(p.free_ips, tuple) or not 1 <= len(p.free_ips) <= 10
            or any(type(n) is not int or n < 0 for n in p.free_ips)):
        return "HOLD inventory"
    required = initial_brokers(p.vcpus) + 1
    issues = [f"subnet-{i}" for i, n in enumerate(p.free_ips, 1) if n < required]
    for field in ("producer", "consumer_restart", "admin_describe"):
        if getattr(p, field) != "pass":
            issues.append(field)
    if p.broker_jmx_required is not False:
        issues.append("broker-JMX")
    elif p.replacement_alert != "pass":
        issues.append("alert-test")
    return "HOLD " + ", ".join(issues) if issues else "REVIEW"


if __name__ == "__main__":
    base = Plan()
    cases = [
        (base, "REVIEW"),
        (replace(base, vcpus=2), "HOLD capacity"),
        (replace(base, memory_gib=49), "HOLD capacity"),
        (replace(base, free_ips=(6, 3)), "HOLD subnet-2"),
        (replace(base, free_ips=()), "HOLD inventory"),
        (replace(base, producer="error"), "HOLD producer"),
        (replace(base, consumer_restart="pending"), "HOLD consumer_restart"),
        (replace(base, admin_describe="timeout"), "HOLD admin_describe"),
        (replace(base, broker_jmx_required=True), "HOLD broker-JMX"),
        (replace(base, replacement_alert="pending"), "HOLD alert-test"),
        (replace(base, free_ips=(6, 3), broker_jmx_required=True,
                 consumer_restart="pending"), "HOLD subnet-2, consumer_restart, broker-JMX"),
        (replace(base, vcpus=46, memory_gib=184, free_ips=(5, 4)), "HOLD subnet-2"),
    ]
    for name, (plan, expected) in zip("ABCDEFGHIJKL", cases, strict=True):
        result = review(plan)
        if result != expected:
            raise AssertionError((name, expected, result))
        print(name, result)

    # Independent expected endpoint counts for selected new-cluster sizes.
    checked = 0
    for cpu, endpoints in [(3, 4), (6, 4), (45, 4), (46, 5), (60, 5), (61, 6)]:
        for ram, ips in product((cpu-1, cpu, 8*cpu, 8*cpu+1),
                                (endpoints-1, endpoints, endpoints+1)):
            expected = (ram in (cpu, 8*cpu) and ips >= endpoints)
            result = review(Plan(cpu, ram, (ips,))) == "REVIEW"
            if result != expected:
                raise AssertionError((cpu, ram, ips))
            checked += 1
    print(f"PASS {len(cases)} scenarios and {checked} boundary checks")
