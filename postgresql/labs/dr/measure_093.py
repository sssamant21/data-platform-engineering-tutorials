"""Synthetic Chapter 093 drill. No database or controller access."""
import re
from datetime import datetime


def utc(value):
    """Require a complete UTC instant without rounding or truncation."""
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
            r"(?:\.[0-9]{1,6})?(?:Z|\+00:00)", value):
        raise ValueError("Expected UTC timestamp with seconds and Z or +00:00")
    # Python 3.10 accepts three or six fractional digits. Pad to six.
    body = value.removesuffix("Z").removesuffix("+00:00")
    whole, _, fraction = body.partition(".")
    return datetime.fromisoformat(whole + "." + fraction.ljust(6, "0") + "+00:00")


def valid_id(key):
    # True and 1.0 compare equal to integer 1 in Python.
    return (type(key) is int and key > 0) or (isinstance(key, str) and bool(key.strip()))


def measure(disruption, accepted, checkpoints, recovered, *, complete):
    """One serial stream of complete checkpoints, ordered by acknowledgment.

    Each checkpoint covers all work through its stated time. Recovered IDs
    indicate individually validated operations, not merely a maximum ID.
    """
    start = utc(disruption)
    elapsed = None if accepted is None else (utc(accepted) - start).total_seconds()
    if elapsed is not None and elapsed < 0:
        raise ValueError("Service acceptance precedes disruption")
    if isinstance(recovered, (str, bytes)):
        raise ValueError("Supply individual recovered IDs")
    validated = set()
    for key in recovered:
        if not valid_id(key) or key in validated:
            raise ValueError("Reconcile empty or duplicate recovered IDs")
        validated.add(key)
    seen = set()
    missing = []
    prior = boundary = None
    for key, value in checkpoints:
        stamp = utc(value)
        if not valid_id(key) or key in seen or stamp > start or (prior and stamp <= prior):
            raise ValueError("Invalid ID, order or incident boundary")
        seen.add(key)
        prior = stamp
        if key not in validated:
            missing.append(key)
        elif not missing:
            boundary = stamp
    if validated - seen:
        raise ValueError("Reconcile unexpected IDs before measurement")
    age = None
    if complete is True and boundary is not None:
        age = (start - boundary).total_seconds()
    return {"point_age_seconds": age, "recovery_seconds": elapsed,
            "known_missing": missing}


START = "2026-01-01T12:00:00Z"
ACCEPTED = "2026-01-01T12:08:30Z"
CHECKPOINTS = [("A", "2026-01-01T11:59:40Z"),
               ("B", "2026-01-01T11:59:50Z"),
               ("C", "2026-01-01T11:59:55Z")]

if __name__ == "__main__":
    print(measure(START, ACCEPTED, CHECKPOINTS, ["A", "C"], complete=True))
