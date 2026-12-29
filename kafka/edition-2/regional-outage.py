"""Part 13 tabletop exercise. No Kafka client, external services or real clock."""
import argparse
import re
from collections import Counter

EXPECTED = tuple(f"e{i:02d}" for i in range(1, 13))
REPORT = EXPECTED[:-1] + ("e11",)
CORRECTED = ("e01", "e02", "e03", "e04", "e05", "e06",
             "e07", "e08", "e09", "e10", "e11", "e12")
REQUIRED = frozenset(("p0", "p1", "p2"))
POINTS = {"p0": 40, "p1": 105, "p2": 70}  # seconds before interruption


def activate(fenced, ready, starts, replay_safe, ages, consistent):
    gates = (fenced, ready, starts, replay_safe)
    if any(type(x) is not bool for x in gates):
        raise ValueError("Use explicit evidence flags")
    exposure = coverage(ages, consistent)
    return "REVIEW" if all(gates) and exposure is not None and exposure <= 120 else "HOLD"


def coverage(ages, consistent):
    if type(consistent) is not bool:
        raise ValueError("Supply consistency evidence")
    if set(ages) - REQUIRED or any(type(x) is not int or x < 0 for x in ages.values()):
        raise ValueError("Invalid partition evidence")
    return max(ages.values()) if consistent and set(ages) == REQUIRED else None


def objectives(ages, elapsed, consistent):
    if elapsed is not None and (type(elapsed) is not int or elapsed < 0):
        raise ValueError("Invalid service interval")
    exposure = coverage(ages, consistent)

    def grade(value, limit):
        if value is None:
            return "UNKNOWN"
        return f"{value}s " + ("PASS" if value <= limit else "MISS")

    return f"RPO {grade(exposure, 120)} | RTO {grade(elapsed, 1200)}"


def reconcile(observed):
    if not isinstance(observed, (list, tuple)) or any(
        type(event) is not str or not re.fullmatch(r"e[0-9]{2}", event) for event in observed
    ):
        raise ValueError("Expected a list or tuple of exercise IDs such as e01")
    want, got = Counter(EXPECTED), Counter(observed)
    missing = ",".join(sorted((want - got).elements())) or "-"
    extra = ",".join(sorted((got - want).elements())) or "-"
    return f"missing={missing} extra={extra}"


def briefing(stage):
    if stage == 1:
        print("12:00 UTC | Order service interrupted. East writer state unknown. Alert received at 12:02.")
        print("12:04 | West ready. East unreachable. Writer fence unconfirmed.")
        print("Verified coverage ages at interruption (seconds):", POINTS)
    elif stage == 2:
        print("12:06 | Independent authority blocks east. Stale write rejected.")
        print("12:09 | West ready. All starts reviewed. Replay protection verified.")
        print("p1: translated start 41, first pending 44, target commit 45.")
        print("Approved isolated recovery reader starts at 41. IDs at 41-43 applied.")
    elif stage == 3:
        print("12:10 | West granted exclusive ownership. East still blocked.")
        print("12:14 | First successful test order. Five-minute load check starts.")
        print("12:19 | Load and customer reads pass. No conflicting writer.")
        print("Expected:", *EXPECTED)
        print("Outcome report:", *REPORT)
    elif stage == 4:
        print("12:22 | Audit: e11 applied once, duplicated by report join.")
        print("12:22 | e12 absent from sink. Acceptance ledger and payload verified.")
        print("12:24 | Approved idempotent repair of e12 confirmed in customer view.")
        print("12:25 | Independent audit and corrected report agree. East fenced.")
        print("Corrected:", *CORRECTED)
    else:
        raise ValueError("Unknown stage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--answers", action="store_true")
    args = parser.parse_args()
    if args.answers:
        print("12:04", activate(False, True, False, False, POINTS, True))
        print("12:09", activate(True, True, True, True, POINTS, True))
        print("12:19", objectives(POINTS, 19 * 60, True))
        print("12:19", reconcile(REPORT))
        print("12:25", reconcile(CORRECTED))
    else:
        briefing(args.stage)
