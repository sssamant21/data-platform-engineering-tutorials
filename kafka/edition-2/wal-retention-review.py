"""Offline PostgreSQL 17 retention estimates. Units: MiB, MiB/min, minutes."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Sample:
    status: str = "reserved"
    safe: int | None = 12288
    uncapped: bool = False
    invalidated: bool = False
    free: int = 20480
    reserve: int = 8192
    wal_rate: int = 256
    disk_rate: int = 192
    needed: int = 40


def assess(s):
    if s.status not in ("reserved", "extended", "unreserved", "lost"):
        raise ValueError("Check slot status")
    if type(s.uncapped) is not bool or type(s.invalidated) is not bool:
        raise ValueError("Check slot flags")
    if s.safe is not None and type(s.safe) is not int:
        raise ValueError("Supply integer safe MiB or None")
    if any(type(v) is not int or v < 0 for v in
           (s.free, s.reserve, s.wal_rate, s.disk_rate, s.needed)):
        raise ValueError("Check nonnegative measurements")
    if s.invalidated or s.status == "lost":
        return "HOLD: slot unusable"
    if s.status == "unreserved" or (s.safe is not None and s.safe <= 0):
        return "ESCALATE: WAL at risk"
    if s.free <= s.reserve:
        return "ESCALATE: disk reserve reached"
    if (s.uncapped != (s.safe is None) or not s.disk_rate
            or (not s.uncapped and not s.wal_rate)):
        return "HOLD: incomplete or inconsistent estimate"
    limits = {"disk": (s.free - s.reserve) // s.disk_rate}
    if not s.uncapped:
        limits["slot"] = s.safe // s.wal_rate
    minutes = min(limits.values())
    bound = "+".join(k for k, v in limits.items() if v == minutes)
    decision = "REVIEW" if minutes > s.needed else "ESCALATE"
    return f"{decision}: {bound} {minutes} min, margin {minutes - s.needed} min"


if __name__ == "__main__":
    base = Sample()
    for name, sample in [
        ("baseline", base),
        ("burst", replace(base, wal_rate=512)),
        ("uncapped", replace(base, safe=None, uncapped=True)),
        ("unknown", replace(base, safe=None)),
        ("at-risk", replace(base, status="unreserved", safe=-16)),
        ("lost", replace(base, status="lost", safe=None, invalidated=True)),
    ]:
        print(name, "|", assess(sample))
