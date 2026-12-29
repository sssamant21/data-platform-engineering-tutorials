"""Chapter 105. Compare synthetic evidence with a narrow local access policy."""
from dataclasses import dataclass, replace
from itertools import combinations

# (platform, workload) -> (expected principal label, approved capability set)
POLICY = {
    ("hubs", "dashboard"): ("reader-mi", frozenset({"receive:orders"})),
    ("hubs", "checkout"): ("writer-mi", frozenset({"send:orders"})),
    ("strimzi", "dashboard"): (
        "reader-cert", frozenset({"read:orders", "describe:orders", "group-read:orders-dashboard"})
    ),
}


@dataclass(frozen=True)
class Evidence:
    platform: str = "hubs"
    workload: str = "dashboard"
    principal: str = "reader-mi"
    server_tls: bool | None = True
    authenticated: bool | None = True
    grants: frozenset[str] | None = frozenset({"receive:orders"})
    allowed_probe: bool | None = True
    forbidden_probe_denied: bool | None = True


def review(e):
    # An observed forbidden success remains urgent even if another check failed.
    if e.forbidden_probe_denied is False:
        return "HOLD forbidden operation succeeded"
    if type(e.platform) is not str or type(e.workload) is not str:
        return "UNKNOWN policy"
    policy = POLICY.get((e.platform, e.workload))
    if policy is None:
        return "UNKNOWN policy"
    identity, required = policy
    for stage, value in (("TLS", e.server_tls), ("authentication", e.authenticated)):
        if type(value) is not bool:
            return "UNKNOWN " + stage
        if not value:
            return "CHECK " + stage
    if e.principal != identity:
        return "CHECK principal"
    if not isinstance(e.grants, frozenset):
        return "UNKNOWN grants"
    if required - e.grants:
        return "CHECK missing permission"
    if e.grants - required:
        return "REVIEW extra permission"
    if e.allowed_probe is not True:
        return "CHECK allowed operation"
    if e.forbidden_probe_denied is not True:
        return "UNKNOWN forbidden operation"
    return "PASS sample"


if __name__ == "__main__":
    reader = Evidence()
    writer = Evidence(workload="checkout", principal="writer-mi",
                      grants=frozenset({"send:orders"}))
    kafka = Evidence(platform="strimzi", principal="reader-cert",
                     grants=frozenset({"read:orders", "describe:orders",
                                       "group-read:orders-dashboard"}))
    cases = [
        (reader, "PASS sample"),
        (writer, "PASS sample"),
        (kafka, "PASS sample"),
        (replace(reader, server_tls=False), "CHECK TLS"),
        (replace(reader, authenticated=False), "CHECK authentication"),
        (replace(reader, principal="writer-mi"), "CHECK principal"),
        (replace(reader, grants=frozenset({"receive:returns"})), "CHECK missing permission"),
        (replace(kafka, grants=kafka.grants - {"group-read:orders-dashboard"}),
         "CHECK missing permission"),
        (replace(reader, grants=reader.grants | writer.grants), "REVIEW extra permission"),
        (replace(reader, grants=None), "UNKNOWN grants"),
        (replace(reader, allowed_probe=False), "CHECK allowed operation"),
        (replace(reader, forbidden_probe_denied=None), "UNKNOWN forbidden operation"),
        (replace(reader, forbidden_probe_denied=False), "HOLD forbidden operation succeeded"),
    ]
    for label, (e, expected) in zip("ABCDEFGHIJKLM", cases, strict=True):
        result = review(e)
        if result != expected:
            raise AssertionError((label, result, expected))
        print(label, result)
    # Check every subset of the required permissions plus one unrelated grant.
    count = 0
    for sample in (reader, writer, kafka):
        pool = sorted(sample.grants | {"send:returns"})
        for size in range(len(pool) + 1):
            for combo in combinations(pool, size):
                grants = frozenset(combo)
                passed = review(replace(sample, grants=grants)) == "PASS sample"
                if passed != (grants == sample.grants):
                    raise AssertionError(combo)
                count += 1
    print(f"PASS {len(cases)} scenarios and {count} grant combinations")
