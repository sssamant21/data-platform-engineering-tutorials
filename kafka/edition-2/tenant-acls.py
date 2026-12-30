"""Offline ACL exercise. Only Read/Write, literal/prefix and wildcard hosts."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    principal: str
    operation: str
    kind: str
    name: str
    pattern: str = "literal"
    effect: str = "allow"


def allowed(rules, who, op, kind, name):
    if op not in ("Read", "Write") or kind not in ("topic", "group"):
        raise ValueError("Unsupported request")
    grant = denied = False
    for r in rules:
        if (r.operation not in ("Read", "Write") or r.kind not in ("topic", "group")
                or "*" in r.principal or not r.principal or not r.name):
            raise ValueError("Unsupported rule")
        if r.pattern not in ("literal", "prefix") or r.effect not in ("allow", "deny"):
            raise ValueError("Unsupported rule")
        if (r.principal, r.operation, r.kind) != (who, op, kind):
            continue
        match = (r.name in ("*", name) if r.pattern == "literal"
                 else name.startswith(r.name))
        if match:
            if r.effect == "deny":
                denied = True
            else:
                grant = True
    return grant and not denied


def policy():
    rules = []
    for tenant in ("red", "blue"):
        topic = tenant + ".orders"
        reader = "User:" + tenant + "-reader"
        rules.extend([
            Rule("User:" + tenant + "-writer", "Write", "topic", topic),
            Rule(reader, "Read", "topic", topic),
            Rule(reader, "Read", "group", tenant + ".audit"),
        ])
    return rules


def consume(rules, reader, topic, group):
    rules = tuple(rules)  # Both decisions must see the same policy.
    topic_ok = allowed(rules, reader, "Read", "topic", topic)
    group_ok = allowed(rules, reader, "Read", "group", group)
    return topic_ok, group_ok


def main():
    rules = policy()
    reader = "User:red-reader"
    if not allowed(rules, "User:red-writer", "Write", "topic", "red.orders"):
        raise RuntimeError("Missing expected write permission")
    print("red-writer red.orders ALLOW")
    for topic, group, expected in [
        ("red.orders", "red.audit", (True, True)),
        ("blue.orders", "red.audit", (False, True)),
        ("red.orders", "blue.audit", (True, False)),
    ]:
        actual = consume(rules, reader, topic, group)
        if actual != expected:
            raise RuntimeError((topic, group, actual))
        result = "ALLOW" if all(actual) else "DENY"
        print(f"red-reader {topic} {group} topic={actual[0]} group={actual[1]} {result}")


if __name__ == "__main__":
    main()
