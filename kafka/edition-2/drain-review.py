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
    communicating: tuple = (10, 11)  # One mutually connected voter group.


def inspect(s):
    if (any(type(x) is not int for x in (s.healthy, s.allowed, s.cpu_m, s.memory_mi))
            or type(s.current) is not bool or type(s.cleaner) is not bool):
        raise ValueError("invalid counters or flags")
    if not 1 <= s.healthy <= 3 or min(s.allowed, s.cpu_m, s.memory_mi) < 0:
        raise ValueError("invalid Ready-target example")
    for ids in (s.isr, s.communicating):
        if (any(type(n) is not int for n in ids) or len(set(ids)) != len(ids)
                or not set(ids) <= {10, 11, 12}):
            raise ValueError("invalid ISR or communicating voter group")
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
    if len(set(s.communicating) - {10}) < 2:
        findings.append("controller majority")
    return findings


base = Sample()
ready = replace(base, healthy=3, allowed=1, isr=(10, 11, 12), communicating=(10, 11, 12))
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
