"""Offline review of two fixed Chapter 035 plans. No Kafka connection."""
import argparse
from dataclasses import dataclass, replace

ORIGINAL = frozenset({101, 102, 103})
EXPANDED = ORIGINAL | {104}


@dataclass(frozen=True)
class Evidence:
    voters: frozenset[int] = ORIGINAL
    ready: frozenset[int] = EXPANDED  # Includes the caught-up observer.
    leader: int = 101
    epoch: int = 10
    version: int = 1
    identity_ok: bool = True
    settled: bool = True
    target_stopped: bool = False


def review(step, e):
    if step not in ("restart", "add", "stop", "remove"):
        raise ValueError("unknown plan step")
    if (e.identity_ok is not True or e.settled is not True or type(e.target_stopped) is not bool
            or type(e.leader) is not int or type(e.version) is not int
            or any(type(n) is not int for n in (*e.voters, *e.ready)) or not e.ready <= EXPANDED):
        return "HOLD | verify identity and final state"
    if e.version not in (0, 1) or (step != "restart" and e.version != 1):
        return "HOLD | check membership mode"
    expected = EXPANDED if step in ("stop", "remove") else ORIGINAL
    if e.voters != expected or e.leader not in e.voters:
        return "HOLD | unexpected membership or leader"
    if e.leader == 103:
        return "HOLD | target is now active"
    if e.leader != 101 or type(e.epoch) is not int or e.epoch != 10:
        return "HOLD | leader changed, refresh baseline"
    if e.target_stopped != (step == "remove") or (e.target_stopped and 103 in e.ready):
        return "HOLD | verify target process state"
    if step == "add" and 104 not in e.ready:
        return "HOLD | observer 104 not ready"
    required = e.voters - {103} if step == "remove" else e.voters
    if not required <= e.ready:
        return "HOLD | expected voter unavailable or behind"
    projected = e.voters | {104} if step == "add" else e.voters
    if step == "remove":
        projected = projected - {103}
    available = projected & e.ready
    if step in ("restart", "stop"):
        available = available - {103}
    return f"REVIEW | projected ready={len(available)} need={len(projected)//2 + 1}"


base = Evidence()
four = replace(base, voters=EXPANDED)
stopped = replace(four, ready=EXPANDED - {103}, target_stopped=True)
CASES = {
    "restart": ("restart", base),
    "lag": ("add", replace(base, ready=ORIGINAL)),
    "static": ("add", replace(base, version=0)),
    "add": ("add", base),
    "timeout": ("stop", replace(four, settled=False)),
    "stop": ("stop", four),
    "remove": ("remove", stopped),
    "election": ("restart", replace(base, leader=102)),
    "mismatch": ("remove", replace(stopped, identity_ok=False)),
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    args = parser.parse_args()
    print(review(*CASES[args.case]))
