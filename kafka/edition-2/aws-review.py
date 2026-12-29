"""Offline Part 17 review. Run alongside the five preceding lesson scripts."""
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
import runpy


def lesson(filename):
    return runpy.run_path(str(Path(__file__).with_name(filename)))


zones = lesson("replica-zones.py")
client = lesson("client-path.py")
storage = lesson("msk-storage.py")
spend = lesson("msk-spend.py")
recovery = lesson("regional-recovery.py")


@dataclass(frozen=True)
class Review:
    leader: str = "tcp"
    volume_gib: int = 700
    billed_gb: int = 700  # Separate fictional quote input, per broker
    exposure: int = 75
    elapsed: int = 780
    replay_retested: bool = False
    isr: frozenset[int] | None = frozenset({0, 1, 2})
    mapping_verified: bool | None = True  # Assumed for the two worked scenarios


def review(plan):
    # The other eleven partitions are assumed healthy in this narrow exercise.
    isr = set(plan.isr) if isinstance(plan.isr, frozenset) else None
    threshold = zones["assess"]("ABC", isr, "A", 2)
    path = client["diagnose"](client["Evidence"](leader=plan.leader))
    _, minimum, margin = storage["size"](2560, 60, plan.volume_gib)
    snapshot = spend["DURING"]
    _, _, _, broker, cpu = spend["summarize"](snapshot)
    drill = recovery["assess"](replace(
        recovery["sample"](plan.exposure, plan.elapsed), mapping_verified=plan.mapping_verified
    ))
    monthly = 2 * spend["subtotal"](3, Decimal("0.20"), plan.billed_gb)
    holds = []
    if threshold != "THRESHOLD_MET":
        holds.append("replicas")
    if path != "PASS sample":
        holds.append("connectivity")
    if margin < 0:
        holds.append("storage")
    if plan.replay_retested is not True:
        holds.append("replay evidence")
    if drill != "PASS sample":
        holds.append("recovery")
    return threshold, path, minimum, margin, broker, cpu, drill, monthly, holds


def checks():
    original = Review()
    revised = Review("ok", 850, 850, 45, 780, True)
    scenarios = [
        (original, ["connectivity", "storage", "replay evidence", "recovery"]),
        (revised, []),
        (replace(revised, isr=frozenset({0, 1})), ["replicas"]),
        (replace(revised, isr=None), ["replicas"]),
        (replace(revised, leader="tcp"), ["connectivity"]),
        (replace(revised, volume_gib=810), ["storage"]),
        (replace(revised, volume_gib=811), []),
        (replace(revised, replay_retested=False), ["replay evidence"]),
        (replace(revised, exposure=61), ["recovery"]),
        (replace(revised, elapsed=901), ["recovery"]),
        (replace(revised, exposure=60, elapsed=900), []),
    ]
    for case, expected in scenarios:
        if review(case)[-1] != expected:
            raise AssertionError(case)
    for name, case, quote in [("original", original, 1284), ("revised", revised, 1374)]:
        threshold, path, minimum, margin, broker, cpu, drill, monthly, holds = review(case)
        if monthly != quote:
            raise AssertionError(monthly)
        print(name, threshold, path)
        print(f"minimum={minimum} GiB margin={float(margin):+.3f} GiB")
        print(f"original replay broker={broker} CPU={cpu}% | recovery={drill}")
        print(f"two-region subtotal USD {monthly:.2f}")
        print("HOLD " + ", ".join(holds) if holds else "READY FOR HUMAN REVIEW")
    print(f"PASS {len(scenarios)} decisions and 2 subtotals")


if __name__ == "__main__":
    checks()
