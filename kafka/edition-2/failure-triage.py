"""Chapter 068. Synthetic observations only. No network or Kafka client."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    free_pct: int
    offline_dirs: int
    leader: bool
    isr: int
    quorum: str


def assess(s):
    """One broker volume, one RF=3 partition, min ISR=2, ELR disabled."""
    if any(type(x) is not int for x in (s.free_pct, s.offline_dirs, s.isr)):
        raise ValueError("Expected integer measurements")
    if not 0 <= s.free_pct <= 100 or s.offline_dirs < 0 or not 0 <= s.isr <= 3:
        raise ValueError("Measurement out of range")
    if type(s.leader) is not bool or (s.leader and not s.isr):
        raise ValueError("Verify leader and ISR evidence")
    if s.quorum not in ("stable", "unstable", "unknown"):
        raise ValueError("Check quorum evidence")
    findings = []
    if s.free_pct <= 10:
        findings.append("capacity pressure")
    if s.offline_dirs:
        findings.append("offline directory")
    if not s.leader:
        findings.append("no partition leader")
    elif s.isr < 2:
        findings.append("below minimum ISR")
    elif s.isr == 2:
        findings.append("at minimum ISR")
    if s.quorum == "unstable":
        findings.append("controller instability")
    elif s.quorum == "unknown":
        findings.append("quorum unverified")
    return findings


CASES = {
    "A": Snapshot(6, 0, True, 3, "stable"),
    "B1": Snapshot(42, 1, True, 2, "stable"),
    "B2": Snapshot(42, 1, True, 1, "stable"),
    "C": Snapshot(42, 0, True, 3, "unstable"),
    "D": Snapshot(8, 1, False, 2, "unknown"),
}


if __name__ == "__main__":
    for name, snapshot in CASES.items():
        print(name, "|", " / ".join(assess(snapshot)) or "no listed warning")
