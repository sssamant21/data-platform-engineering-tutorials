"""Offline rehearsal for orders partition 4. No AWS or Kafka APIs."""
from itertools import product

ZONES = {"A", "B", "C"}
SCENARIOS = [
    # name, replica zones, current in-sync broker IDs, unavailable zone, minISR
    ("spread", "ABC", {0, 1, 2}, "A", 2),
    ("lagging", "ABC", {0, 1}, "A", 2),
    ("concentrated", "AAB", {0, 1, 2}, "A", 2),
    ("strict", "ABC", {0, 1, 2}, "A", 3),
    ("missing", "ABC", None, "A", 2),
]


def assess(zones, isr, lost, minimum):
    """Assume acks=all, three distinct brokers and no replica catch-up."""
    if (not isinstance(zones, str) or len(zones) != 3 or not set(zones) <= ZONES
            or not isinstance(isr, set) or any(type(i) is not int for i in isr)
            or not isr <= {0, 1, 2} or type(lost) is not str or lost not in ZONES
            or type(minimum) is not int or not 1 <= minimum <= 3):
        return "UNKNOWN"
    remaining = sum(zones[i] != lost for i in isr)
    if not remaining:
        return "NO_ISR"
    return "THRESHOLD_MET" if remaining >= minimum else "BELOW_MIN"


def tests():
    # Independent count = current ISR size minus in-sync replicas lost.
    checked = 0
    for zones, mask, lost, minimum in product(
            ("ABC", "AAB"), range(8), sorted(ZONES), (1, 2, 3)):
        isr = {i for i in range(3) if mask & (1 << i)}
        failed = {i for i, zone in enumerate(zones) if zone == lost}
        count = len(isr) - len(isr & failed)
        expected = ("NO_ISR" if count == 0 else
                    "BELOW_MIN" if count < minimum else "THRESHOLD_MET")
        if assess(zones, isr, lost, minimum) != expected:
            raise AssertionError((zones, isr, lost, minimum))
        checked += 1
    invalid = [("AB", {0}, "A", 2), ("ABC", None, "A", 2),
               ("ABC", {3}, "A", 2), ("ABC", {0}, "D", 2),
               ("ABC", {0}, "A", 0), ("ABC", {True}, "A", 2)]
    for args in invalid:
        if assess(*args) != "UNKNOWN":
            raise AssertionError(args)
    print(f"PASS {checked} combinations and {len(invalid)} invalid inputs")


if __name__ == "__main__":
    tests()
    for name, *args in SCENARIOS:
        print(name, assess(*args))
