"""Offline audit of consecutive synthetic scrape slots, not a PromQL engine."""
import csv
from pathlib import Path

TIMES = range(0, 76, 15)
BROKERS = ("b10", "b11", "b12")
FIELDS = ["second", "instance", "up", "orders_total"]


def audit(rows):
    samples = {}
    for row in rows:
        if set(row) != set(FIELDS) or None in row.values():
            raise ValueError("Malformed row")
        t, broker = int(row["second"]), row["instance"]
        key = t, broker
        if t not in TIMES or broker not in BROKERS or key in samples:
            raise ValueError("Unexpected or duplicate slot")
        up, raw = row["up"], row["orders_total"]
        if up not in ("0", "1") or (up == "0" and raw):
            raise ValueError("Inconsistent scrape")
        if raw and not (raw.isascii() and raw.isdecimal()):
            raise ValueError("Expected a nonnegative integer count")
        samples[key] = up, int(raw) if raw else None

    result = []
    for t in TIMES:
        states = []
        for broker in BROKERS:
            up, value = samples.get((t, broker), (None, None))
            previous = samples.get((t - 15, broker), (None, None))[1]
            if up is None:
                state = "NO_ROW"
            elif up == "0":
                state = "DOWN"
            elif value is None:
                state = "NO_METRIC"
            elif previous is None:
                state = "BASE"
            elif value < previous:
                state = "RESET?"
            elif value == previous:
                state = "ZERO"
            else:
                state = f"+{value - previous}"
            states.append(state)
        result.append((t, *states))
    return result


if __name__ == "__main__":
    with Path(__file__).with_name("scrape-slots.csv").open(
            newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected header")
        print("s", *BROKERS)
        for observation in audit(reader):
            print(*observation)
