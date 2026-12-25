"""Chapter 040. Offline worksheet for a Ready target and one matching PDB."""
import argparse
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Sample:
    healthy: int = 2
    allowed: int = 0
    current: bool = True
    cpu_m: int = 2100
    memory_mi: int = 5120
    zone: str = "A"
    isr: tuple = (10, 11)
    cleaner: bool = False


def inspect(s):
    if not 1 <= s.healthy <= 3 or min(s.allowed, s.cpu_m, s.memory_mi) < 0:
        raise ValueError("invalid Ready-target example")
    if len(set(s.isr)) != len(s.isr) or not set(s.isr) <= {10, 11, 12}:
        raise ValueError("invalid ISR")
    findings = []
    if not s.current or s.allowed > max(0, s.healthy - 2):
        findings.append("refresh PDB")
    elif s.allowed == 0:
        findings.append("PDB blocks eviction")
    if s.cleaner:
        findings.append("check Drain Cleaner handoff")
    if s.zone != "A":
        findings.append("volume zone")
    if s.cpu_m < 2250:
        findings.append("CPU")
    if s.memory_mi < 4608:
        findings.append("memory")
    if len(set(s.isr) - {10}) < 2:
        findings.append("ISR")
    return findings


base = Sample()
ready = replace(base, healthy=3, allowed=1, isr=(10, 11, 12))
fit = replace(ready, cpu_m=2500)
CASES = {
    "initial": base,
    "recovered": ready,
    "other-zone": replace(fit, zone="B"),
    "cleaner": replace(fit, cleaner=True),
    "review": fit,
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES, nargs="?")
    choice = parser.parse_args().case
    for name in ([choice] if choice else CASES):
        reasons = inspect(CASES[name])
        print(name, "|", ", ".join(reasons) if reasons else "continue wider review")
