"""Synthetic Google Cloud maintenance handoffs. No cloud actions."""
from dataclasses import dataclass, replace
from itertools import product

# Local runbook assignments for the first investigation.
CONTACT = {
    "strimzi": {"broker": "Kafka platform", "client": "Application"},
    "managed": {"broker": "Cloud platform", "client": "Application"},
}


@dataclass(frozen=True)
class Sample:
    model: str
    incident: str = "broker"
    full_isr: bool | None = True
    all_leaders: bool | None = True
    client_progress: bool | None = True
    sink_verified: bool | None = True


def upscale(current_cpu, current_gib, brokers, target_cpu, target_gib):
    """Whole-unit exercise. Screen only the default per-broker decrease guard."""
    if any(type(x) is not int or x <= 0 for x in
           (current_cpu, current_gib, brokers, target_cpu, target_gib)):
        raise ValueError("positive whole inputs required")
    if (brokers < 3 or brokers * 15 < current_cpu or current_cpu < brokers
            or not current_cpu <= current_gib <= 8 * current_cpu
            or not target_cpu <= target_gib <= 8 * target_cpu
            or target_cpu < current_cpu or target_gib < current_gib
            or (target_cpu, target_gib) == (current_cpu, current_gib)):
        raise ValueError("expected a consistent baseline and an upscale")
    after = max(brokers, (target_cpu + 14) // 15)
    # Compare per-broker averages without floating-point rounding.
    held = [name for name, old, new in (("cpu", current_cpu, target_cpu),
                                       ("memory", current_gib, target_gib))
            if 10 * new * brokers < 9 * old * after]
    return after, held


def assess(s):
    if type(s.model) is not str or type(s.incident) is not str:
        return "Unassigned | CHECK inventory"
    owner = CONTACT.get(s.model, {}).get(s.incident)
    if owner is None:
        return "Unassigned | CHECK inventory"
    checks = (s.full_isr, s.all_leaders, s.client_progress, s.sink_verified)
    if any(value is False for value in checks):
        status = "HOLD"
    elif any(value is not True for value in checks):
        status = "UNKNOWN"
    else:
        status = "REVIEW"
    return f"{owner} | {status}"


if __name__ == "__main__":
    gke = Sample("strimzi")
    service = Sample("managed")
    cases = [
        (replace(gke, full_isr=False), "Kafka platform | HOLD"),
        (replace(service, full_isr=False), "Cloud platform | HOLD"),
        (replace(service, incident="client", client_progress=False), "Application | HOLD"),
        (replace(gke, incident="client", sink_verified=None), "Application | UNKNOWN"),
        (replace(service, all_leaders=False, sink_verified=None), "Cloud platform | HOLD"),
        (replace(service, model="unrecorded"), "Unassigned | CHECK inventory"),
        (gke, "Kafka platform | REVIEW"),
        (service, "Cloud platform | REVIEW"),
    ]
    for label, (sample, expected) in zip("ABCDEFGH", cases, strict=True):
        result = assess(sample)
        if result != expected:
            raise AssertionError((label, result, expected))
        print(label, result)

    totals = {"HOLD": 0, "UNKNOWN": 0, "REVIEW": 0}
    for model, incident in product(("strimzi", "managed"), ("broker", "client")):
        for values in product((True, False, None), repeat=4):
            result = assess(Sample(model, incident, *values))
            status = result.split(" | ")[1]
            expected = ("REVIEW" if values.count(True) == 4 else
                        "UNKNOWN" if values.count(False) == 0 else "HOLD")
            if status != expected:
                raise AssertionError((model, incident, values, result))
            totals[status] += 1
    if totals != {"HOLD": 260, "UNKNOWN": 60, "REVIEW": 4}:
        raise AssertionError(totals)
    print("PASS 8 handoffs and 324 evidence combinations")
