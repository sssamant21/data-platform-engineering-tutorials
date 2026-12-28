"""Offline, single-change policy for the Chapter 095 lab only."""
import json
import sys
from pathlib import Path

# Independent approval record. In CI protect the policy from candidate edits.
APPROVED = {
    "apiVersion": "kafka.strimzi.io/v1",
    "kind": "KafkaTopic",
    "metadata": {"name": "orders", "namespace": "streaming",
                 "labels": {"strimzi.io/cluster": "lab-7"}},
    "spec": {"partitions": 12, "replicas": 3,
             "config": {"cleanup.policy": "delete", "retention.bytes": -1,
                        "retention.ms": 172800000}},
}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def compare(actual, expected, path="root"):
    if type(actual) is not type(expected):
        return f"{path} type"
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            return f"{path} fields"
        for key in expected:
            problem = compare(actual[key], expected[key], f"{path}.{key}")
            if problem:
                return problem
    elif actual != expected:
        return f"{path} value"
    return None


def invalid_constant(value):
    raise ValueError(value)


def check(raw):
    try:
        candidate = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)
        problem = compare(candidate, APPROVED)
    except (ValueError, RecursionError):
        return 2, "ERROR invalid or duplicate JSON"
    if problem:
        return 1, f"REJECT {problem}"
    return 0, "PASS manifest only"


def tests():
    good = json.dumps(APPROVED)
    cases = [(good, 0), (json.dumps(APPROVED, sort_keys=True), 0),
             ("{}", 1), ("null", 1), ("{", 2), ('{"x":1,"x":2}', 2)]
    for old, new in [
        ("172800000", "3600000"), ("172800000", "86400000"),
        ("172800000", '"172800000"'), ("172800000", "true"),
        ("172800000", "172800000.0"), ("lab-7", "lab-8"),
        ("streaming", "other"), ("orders", "payments"),
        ('"partitions": 12', '"partitions": 6'),
        ('"replicas": 3', '"replicas": 1'), ("delete", "compact"),
        ('"retention.bytes": -1', '"retention.bytes": 100'),
        ('"spec":', '"extra": 1, "spec":'),
        ('"replicas": 3, ', ''),
    ]:
        cases.append((good.replace(old, new), 1))
    for raw, expected in cases:
        if check(raw)[0] != expected:
            raise AssertionError((expected, check(raw)))
    print(f"PASS {len(cases)} policy checks")


def main():
    if len(sys.argv) != 2:
        print("ERROR supply a JSON path or --test")
        return 2
    if sys.argv[1] == "--test":
        tests()
        return 0
    try:
        raw = Path(sys.argv[1]).read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError):
        print("ERROR cannot read input")
        return 2
    code, result = check(raw)
    print(result)
    return code


if __name__ == "__main__":
    sys.exit(main())
