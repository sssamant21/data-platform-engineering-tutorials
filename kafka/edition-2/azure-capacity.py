"""Offline Event Hubs Standard estimates with fictional USD prices."""
from decimal import Decimal as D
from itertools import product

# Rates per second in order: ingress bytes, ingress events, egress bytes, egress events.
MAX_STANDARD_TUS = 40
LIMITS = (1_000_000, 1_000, 2_000_000, 4_096)
OBSERVED = (90_000_000, 108_000, 456_000_000, 547_200)
REQUESTED = (90_000_000, 108_000, 630_000_000, 756_000)


def minimum(totals, seconds=60):
    """Return four rate floors using one aligned interval of whole counts."""
    if (type(seconds) is not int or seconds <= 0
            or not isinstance(totals, (list, tuple)) or len(totals) != 4):
        raise ValueError("invalid interval or metric count")
    if any(type(v) is not int or v < 0 for v in totals):
        raise ValueError("missing or invalid total")
    return tuple((v + seconds * cap - 1) // (seconds * cap)
                 for v, cap in zip(totals, LIMITS))


def price(hourly_highs, billable_events):
    hourly_highs = tuple(hourly_highs)
    if len(hourly_highs) != 720:
        raise ValueError("Supply all 720 hourly peaks for the fictional month")
    if any(type(h) is not int or not 1 <= h <= MAX_STANDARD_TUS for h in hourly_highs):
        raise ValueError("expected 1 through 40 TUs per hour for this Standard worksheet")
    if type(billable_events) is not int or billable_events < 0:
        raise ValueError("invalid billable event count")
    return sum(hourly_highs) * D("0.04") + billable_events * D("0.025") / 1_000_000


def tests():
    count = 0
    for axis, units, delta in product(range(4), (1, 4, 6), (-1, 0, 1)):
        totals = [0] * 4
        totals[axis] = LIMITS[axis] * units * 60 + delta
        if max(minimum(totals)) != units + int(delta > 0):
            raise AssertionError(totals)
        count += 1
    for totals in [(), (1, 2, 3, None), (1, -1, 2, 3), (True, 2, 3, 4)]:
        try:
            minimum(totals)
        except ValueError:
            continue
        raise AssertionError(totals)
    if minimum(OBSERVED) != (2, 2, 4, 3) or minimum(REQUESTED) != (2, 2, 6, 4):
        raise AssertionError("unexpected rate floors")
    print(f"PASS {count} boundaries, 4 invalid inputs and 2 traffic profiles")


if __name__ == "__main__":
    tests()
    for name, totals in (("observed", OBSERVED), ("requested", REQUESTED)):
        floors = minimum(totals)
        print(f"{name} {floors} floor={max(floors)} TU")
    events = 1800 * 3600 * 720
    for hours, expected in [(0, "231.84"), (60, "236.64"), (720, "289.44")]:
        cost = price([6] * hours + [4] * (720 - hours), events)
        if cost != D(expected):
            raise AssertionError(cost)
        print(f"{hours} hours at 6 TU: USD {cost:.2f}")
