"""Synthetic observations only. This exercise has no cluster access."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Sample:
    uid: str = "orders-uid-1"
    topic_id: str = "orders-topic-1"
    target: str = "lab-7/streaming/orders"
    revision: str = "r12"
    desired: int = 12
    sync: str = "Synced"
    live: int = 12
    generation: int = 8
    observed: int | None = 8
    ready: str = "True"
    kafka: int | None = 12
    probe: str = "pass"


def diagnose(s):
    # The caller supplies a normalized snapshot from the exercise.
    if (s.target, s.uid, s.topic_id) != ("lab-7/streaming/orders", "orders-uid-1", "orders-topic-1"):
        return "CHECK TARGET"
    if type(s.desired) is not int or s.revision != "r12" or s.desired != 12:
        return "CHECK REVISION"
    if type(s.live) is not int or s.sync != "Synced" or s.live != s.desired:
        return "CHECK ARGO DIFF"
    if (type(s.generation) is not int or s.generation < 1
            or type(s.observed) is not int or s.observed != s.generation):
        return "CHECK GENERATION"
    if s.ready != "True":
        return "CHECK CONDITION"
    if type(s.kafka) is not int or s.kafka != s.desired:
        return "CHECK KAFKA"
    if s.probe != "pass":
        return "CHECK APPLICATION"
    return "VERIFIED SAMPLE"


BASE = Sample()
CASES = [
    ("A", replace(BASE, revision="r6", desired=6, live=6, generation=7,
                  observed=7, kafka=6, probe="pending"), "CHECK REVISION"),
    ("B", replace(BASE, sync="OutOfSync", live=6, generation=7,
                  observed=7, kafka=6, probe="pending"), "CHECK ARGO DIFF"),
    ("C", replace(BASE, observed=7, kafka=6, probe="pending"), "CHECK GENERATION"),
    ("D", replace(BASE, ready="False", kafka=6, probe="pending"), "CHECK CONDITION"),
    ("E", replace(BASE, kafka=6, probe="pending"), "CHECK KAFKA"),
    ("F", replace(BASE, probe="fail"), "CHECK APPLICATION"),
    ("G", BASE, "VERIFIED SAMPLE"),
]


if __name__ == "__main__":
    extra = [
        (replace(BASE, target="lab-8/streaming/orders"), "CHECK TARGET"),
        (replace(BASE, desired=6), "CHECK REVISION"),
        (replace(BASE, live=6), "CHECK ARGO DIFF"),
        (replace(BASE, observed=None), "CHECK GENERATION"),
        (replace(BASE, observed=9), "CHECK GENERATION"),
        (replace(BASE, ready="Unknown"), "CHECK CONDITION"),
        (replace(BASE, kafka=None), "CHECK KAFKA"),
        (replace(BASE, probe="pending"), "CHECK APPLICATION"),
    ]
    for name, sample, expected in CASES:
        result = diagnose(sample)
        if result != expected:
            raise AssertionError((name, expected, result))
        print(name, result)
    for sample, expected in extra:
        if diagnose(sample) != expected:
            raise AssertionError((sample, expected))
    print(f"PASS {len(CASES)} snapshots and {len(extra)} additional checks")
