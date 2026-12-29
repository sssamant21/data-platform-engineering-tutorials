"""Chapter 071. Synthetic one-day UTC exercise, no external access."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    minute: int  # minute within 10:00-10:59 UTC
    checked: int
    late: int
    gap0: int
    gap1: int
    offline: int
    urp: int


def review(windows, expected, observed, scope_checked, minute):
    if type(minute) is not int or not 0 <= minute <= 59:
        raise ValueError("Supply the review minute in the 10 UTC hour")
    if not all(isinstance(ids, (list, tuple)) for ids in (expected, observed)):
        raise ValueError("Provide lists or tuples of event IDs")
    if type(scope_checked) is not bool:
        raise ValueError("Provide a Boolean scope decision")
    if any(not isinstance(x, str) or not x.strip() for x in (*expected, *observed)):
        raise ValueError("Invalid event ID")
    if not expected or len(set(expected)) != len(expected):
        raise ValueError("Expected IDs must be present and unique")
    previous = None
    streak = 0
    for w in windows:
        if any(type(v) is not int or v < 0 for v in vars(w).values()):
            raise ValueError("Invalid measurement")
        if w.minute > minute or w.late > w.checked or (previous is not None and w.minute <= previous):
            raise ValueError("Check UTC order and counts")
        if previous is None or w.minute != previous + 1:
            streak = 0
        ok = (w.checked == 100 and w.late < 5 and max(w.gap0, w.gap1) <= 10
              and w.offline == w.urp == 0)
        streak = streak + 1 if ok else 0
        previous = w.minute
    if previous != minute:
        streak = 0
    want, got = Counter(expected), Counter(observed)
    missing = sum((want - got).values())
    extra = sum((got - want).values())
    ready = streak >= 3 and not missing and not extra and scope_checked
    return streak, missing, extra, "REVIEW" if ready else "HOLD"


EXPECTED = [f"e{i:02d}" for i in range(1, 46)]
WINDOWS = [
    Window(8, 100, 0, 10, 15, 0, 0),
    Window(9, 100, 0, 8, 10, 0, 0),
    Window(10, 100, 0, 7, 9, 0, 0),
    Window(11, 100, 0, 6, 8, 0, 0),
    Window(12, 100, 0, 5, 7, 0, 0),
    Window(13, 100, 0, 5, 5, 0, 0),
]


if __name__ == "__main__":
    mismatch = EXPECTED[:-1] + ["e44"]
    for minute, events, scope in [
        (10, EXPECTED[:-1], False),
        (11, mismatch, False),
        (12, EXPECTED, False),
        (13, EXPECTED, True),
    ]:
        rows = [w for w in WINDOWS if w.minute <= minute]
        streak, missing, extra, decision = review(rows, EXPECTED, events, scope, minute)
        print(f"10:{minute} streak={streak} missing={missing} extra={extra} "
              f"scope={scope} {decision}")
