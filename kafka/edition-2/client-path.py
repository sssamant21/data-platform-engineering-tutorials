"""Synthetic EKS-to-MSK evidence. No network calls or credentials."""
from dataclasses import dataclass, replace

# Resource labels stand in for the exact ARNs in one approved lab cluster.
REQUIRED = frozenset({
    ("Connect", "cluster/orders-lab"),
    ("DescribeTopic", "topic/orders"),
    ("ReadData", "topic/orders"),
    ("DescribeGroup", "group/orders-dashboard"),
    ("AlterGroup", "group/orders-dashboard"),
})


@dataclass(frozen=True)
class Evidence:
    target: str = "orders-lab"
    port: int = 9098
    role: str = "orders-reader"
    # Outcomes of independent observations at each layer, not live probes.
    bootstrap: str = "ok"
    metadata: str = "ok"
    leader: str = "ok"
    coordinator: str | None = "ok"
    grants: frozenset | None = REQUIRED
    delivery: str = "verified"


def diagnose(s):
    if s.target != "orders-lab" or type(s.port) is not int or s.port != 9098:
        return "CHECK target/listener"
    if s.role != "orders-reader":
        return "CHECK workload identity"
    for label, value in [("bootstrap", s.bootstrap), ("metadata", s.metadata),
                         ("leader", s.leader), ("coordinator", s.coordinator)]:
        if value != "ok":
            return f"CHECK {label} {value}" if value in (
                "dns", "tcp", "tls", "sasl", "denied") else f"UNKNOWN {label}"
    if not isinstance(s.grants, (set, frozenset)) or any(
            type(pair) is not tuple or len(pair) != 2
            or any(type(x) is not str or not x.strip() for x in pair)
            for pair in s.grants):
        return "UNKNOWN permissions"
    missing = sorted(REQUIRED - s.grants)
    if missing:
        return "REVIEW " + ", ".join(f"{a} on {r}" for a, r in missing)
    if s.delivery != "verified":
        return "CHECK delivery"
    return "PASS sample"


if __name__ == "__main__":
    base = Evidence()
    join = ("AlterGroup", "group/orders-dashboard")
    cases = [
        ("A", base, "PASS sample"),
        ("B", replace(base, port=9094), "CHECK target/listener"),
        ("C", replace(base, role="node-role"), "CHECK workload identity"),
        ("D", replace(base, bootstrap="dns"), "CHECK bootstrap dns"),
        ("E", replace(base, bootstrap="tls"), "CHECK bootstrap tls"),
        ("F", replace(base, bootstrap="sasl"), "CHECK bootstrap sasl"),
        ("G", replace(base, metadata="denied"), "CHECK metadata denied"),
        ("H", replace(base, leader="tcp"), "CHECK leader tcp"),
        ("I", replace(base, coordinator="tcp"), "CHECK coordinator tcp"),
        ("J", replace(base, grants=(REQUIRED - {join}) |
                      {("AlterGroup", "group/other")}),
         "REVIEW AlterGroup on group/orders-dashboard"),
        ("K", replace(base, coordinator=None), "UNKNOWN coordinator"),
        ("L", replace(base, delivery="late"), "CHECK delivery"),
    ]
    for name, sample, expected in cases:
        result = diagnose(sample)
        if result != expected:
            raise AssertionError((name, result, expected))
        print(name, result)
    for action, resource in sorted(REQUIRED):
        result = diagnose(replace(base, grants=REQUIRED - {(action, resource)}))
        if result != f"REVIEW {action} on {resource}":
            raise AssertionError(result)
    print("PASS 12 scenarios and 5 individual permission omissions")
