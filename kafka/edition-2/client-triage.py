"""Chapter 069. Synthetic traces only, no Kafka connection."""
from dataclasses import dataclass


def nonnegative(*values):
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("Use nonnegative integer observations")


def producer(call_ms, free_bytes, waiting, outcome):
    nonnegative(call_ms, free_bytes, waiting)
    if outcome == "caller wait expired":
        return "check eventual delivery result"
    if outcome == "batch expired":
        return "investigate delivery and retries"
    if outcome == "admission timeout":
        if free_bytes == 0 and waiting > 0:
            return "investigate buffer pressure"
        return "check metadata and buffer history"
    raise ValueError("Expected a documented trace outcome")


@dataclass(frozen=True)
class Progress:
    end: int
    position: int
    durable: int
    committed: int
    poll_age_s: int


def consumer(p):
    nonnegative(p.end, p.position, p.durable, p.committed, p.poll_age_s)
    if max(p.committed, p.durable) > p.position or p.position > p.end:
        raise ValueError("Recheck snapshot timing and assignment")
    findings = []
    if p.poll_age_s * 1000 >= 30000:
        findings.append("poll budget reached")
    if p.committed > p.durable:
        findings.append("commit ahead of durable work")
    if p.position > p.durable:
        findings.append("check processing")
    if p.durable > p.committed:
        findings.append("check commits")
    if p.end > p.position:
        findings.append("check fetch progress")
    return " / ".join(findings) or "aligned snapshot"


if __name__ == "__main__":
    for name, trace in {
        "P1": (5000, 0, 4, "admission timeout"),
        "P2": (3, 8192, 0, "batch expired"),
        "P3": (2, 8192, 0, "caller wait expired"),
    }.items():
        print(name, producer(*trace))
    for name, snapshot in {
        "C1": Progress(1400, 1200, 1100, 1100, 34),
        "C2": Progress(1400, 1400, 1400, 1100, 1),
        "C3": Progress(1400, 1400, 1300, 1400, 1),
        "C4": Progress(1400, 1400, 1400, 1400, 1),
    }.items():
        print(name, consumer(snapshot))
