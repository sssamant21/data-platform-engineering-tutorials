"""Offline migration evidence. No Kafka, Azure or network calls."""
from collections import Counter
from dataclasses import dataclass, replace
from itertools import permutations


@dataclass(frozen=True)
class Event:
    event_id: str
    key: str
    state: str


SOURCE = tuple(Event(f"{key}{i}", key, state)
               for key in ("A", "B")
               for i, state in enumerate(("placed", "paid", "shipped"), 1))
BY_ID = {e.event_id: e for e in SOURCE}
INTERLEAVED = tuple(BY_ID[i] for i in ("B1", "A1", "A2", "B2", "B3", "A3"))


def reconcile(events):
    # Compare applied business effects for a closed test interval.
    if not isinstance(events, (tuple, list)) or any(
            not isinstance(e, Event) or any(type(x) is not str or not x.strip()
                                            for x in (e.event_id, e.key, e.state))
            for e in events):
        return "unknown"
    counts = Counter(e.event_id for e in events)
    issues = []
    if set(BY_ID) - counts.keys():
        issues.append("missing")
    if counts.keys() - set(BY_ID):
        issues.append("unexpected")
    if any(n > 1 for n in counts.values()):
        issues.append("duplicate")
    if any(e.event_id in BY_ID and BY_ID[e.event_id] != e for e in events):
        issues.append("changed")
    if not issues:
        for key in ("A", "B"):
            if [e for e in events if e.key == key] != [e for e in SOURCE if e.key == key]:
                issues.append("order")
                break
    return ",".join(issues) or "matched"


@dataclass(frozen=True)
class Evidence:
    producer: str = "pass"
    consumer: str = "pass"
    describe: str = "pass"
    retention_workflow: str = "pass"
    effects: tuple[Event, ...] = INTERLEAVED
    idle_reconnect: str = "pass"  # Synthetic outcome, independent of the initial send


def decision(e):
    findings = []
    for field in ("producer", "consumer", "describe", "retention_workflow", "idle_reconnect"):
        status = getattr(e, field)
        if status != "pass":
            findings.append(field + "=" + (status if status in ("fail", "pending") else "unknown"))
    result = reconcile(e.effects)
    if result != "matched":
        findings.append("effects=" + result)
    return "HOLD " + " ".join(findings) if findings else "PASS sample"


if __name__ == "__main__":
    base = Evidence()
    cases = [
        (base, "PASS sample"),
        (replace(base, producer="fail"), "HOLD producer=fail"),
        (replace(base, consumer="pending"), "HOLD consumer=pending"),
        (replace(base, describe="timeout"), "HOLD describe=unknown"),
        (replace(base, retention_workflow="fail"), "HOLD retention_workflow=fail"),
        (replace(base, effects=SOURCE[:-1]), "HOLD effects=missing"),
        (replace(base, effects=SOURCE + SOURCE[:1]), "HOLD effects=duplicate"),
        (replace(base, effects=SOURCE[:-1] + SOURCE[:1]), "HOLD effects=missing,duplicate"),
        (replace(base, effects=SOURCE[::-1]), "HOLD effects=order"),
        (replace(base, effects=(replace(SOURCE[0], state="paid"),) + SOURCE[1:]),
         "HOLD effects=changed"),
        (replace(base, effects=SOURCE + (Event("C1", "C", "placed"),)),
         "HOLD effects=unexpected"),
        (replace(base, describe="pending", effects=SOURCE[:-1]),
         "HOLD describe=pending effects=missing"),
    ]
    for label, (case, expected) in zip("ABCDEFGHIJKL", cases, strict=True):
        result = decision(case)
        if result != expected:
            raise AssertionError((label, result, expected))
        print(label, result)

    accepted = 0
    for seq in permutations(SOURCE):
        pos = {event.event_id: i for i, event in enumerate(seq)}
        valid = pos["A1"] < pos["A2"] < pos["A3"] and pos["B1"] < pos["B2"] < pos["B3"]
        if (reconcile(seq) == "matched") != valid:
            raise AssertionError(seq)
        accepted += int(valid)
    if accepted != 20:
        raise AssertionError(accepted)
    print(f"PASS {len(cases)} scenarios and 720 permutations ({accepted} valid)")
