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
