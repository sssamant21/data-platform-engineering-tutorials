"""Offline review of normalized evidence for one managed Kafka SASL reader."""
from dataclasses import dataclass, replace
from itertools import product

READER = "User:dashboard@orders-lab.iam.gserviceaccount.com"
# Each summary covers one resource after checking all applicable patterns.
# Operation sets include effective permissions, including any implied access.
@dataclass(frozen=True)
class Rules:
    covered: bool | None
    allow: frozenset = frozenset()
    deny: frozenset = frozenset()


TOPIC = Rules(True, frozenset({"Read", "Describe"}))
GROUP = Rules(True, frozenset({"Read", "Describe"}))


@dataclass(frozen=True)
class Sample:
    tls: bool | None = True
    principal: str = READER
    connect: bool | None = True
    sasl: bool | None = True
    topic: Rules = TOPIC
    group: Rules = GROUP
    read_verified: bool | None = True
    write_denied: bool | None = True


def access(rules, operation):
    if (not isinstance(rules, Rules) or type(rules.covered) is not bool
            or type(rules.allow) is not frozenset or type(rules.deny) is not frozenset
            or not (rules.allow | rules.deny) <= {"Describe", "Read", "Write"}):
        return "UNKNOWN"
    if rules.covered is False:
        return "DEFAULT ALLOW" if not (rules.allow or rules.deny) else "UNKNOWN"
    if operation in rules.deny or operation not in rules.allow:
        return "DENY"
    return "ALLOW"


def review(s):
    if s.tls is not True:
        return "CHECK TLS"
    if s.principal != READER:
        return "CHECK identity"
    if s.connect is not True:
        return "CHECK IAM connect"
    if s.sasl is not True:
        return "CHECK SASL"
    for label, rules, operation in [
        ("topic", s.topic, "Describe"), ("topic", s.topic, "Read"),
        ("group", s.group, "Describe"), ("group", s.group, "Read"),
    ]:
        result = access(rules, operation)
        if result != "ALLOW":
            return f"{result} {label} {operation}"
    if access(s.topic, "Write") != "DENY":
        return "REVIEW topic Write"
    if s.read_verified is not True or s.write_denied is not True:
        return "CHECK operation evidence"
    return "PASS sample"


if __name__ == "__main__":
    base = Sample()
    cases = [
        (base, "PASS sample"),
        (replace(base, tls=False), "CHECK TLS"),
        (replace(base, principal="User:other"), "CHECK identity"),
        (replace(base, connect=False), "CHECK IAM connect"),
        (replace(base, sasl=False), "CHECK SASL"),
        (replace(base, group=Rules(True)), "DENY group Describe"),
        (replace(base, group=Rules(False)), "DEFAULT ALLOW group Describe"),
        (replace(base, group=Rules(None)), "UNKNOWN group Describe"),
        (replace(base, group=replace(GROUP, deny=frozenset({"Read"}))), "DENY group Read"),
        (replace(base, topic=replace(TOPIC, allow=TOPIC.allow | {"Write"})), "REVIEW topic Write"),
        (replace(base, write_denied=None), "CHECK operation evidence"),
        (replace(base, read_verified=False), "CHECK operation evidence"),
        (replace(base, topic=Rules(False)), "DEFAULT ALLOW topic Describe"),
    ]
    for label, (evidence, expected) in zip("ABCDEFGHIJKLM", cases, strict=True):
        result = review(evidence)
        if result != expected:
            raise AssertionError((label, result, expected))
        print(label, result)
    checked = 0
    for topic, group in product((None, False, True), repeat=2):
        for read, denied in product((None, False, True), repeat=2):
            sample = replace(base, topic=TOPIC if topic else Rules(topic),
                             group=GROUP if group else Rules(group),
                             read_verified=read, write_denied=denied)
            if (review(sample) == "PASS sample") != all((topic, group, read, denied)):
                raise AssertionError(sample)
            checked += 1
    print(f"PASS {len(cases)} scenarios and {checked} evidence combinations")
