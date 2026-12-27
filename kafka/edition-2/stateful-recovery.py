"""Chapter 090. Offline restoration model with an independent SQLite replay."""
import argparse
import sqlite3
from contextlib import closing

# offset, event ID, customer, cents. One synthetic partition with contiguous offsets.
INPUT = ((0, "e1", "Ada", 1000), (1, "e2", "Bo", 500),
         (2, "e3", "Ada", 700), (3, "e4", "Cy", 300),
         (4, "e5", "Bo", 200), (5, "e6", "Ada", 100))
# Committed replacement values covering input [0, 4).
CHANGES = (("Ada", 1000), ("Bo", 500), ("Ada", 1700), ("Cy", 300))
CASES = ("clean", "compacted", "stale", "shifted", "ahead", "incomplete")


def replay(events, end):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE orders(pos INTEGER PRIMARY KEY, event TEXT, customer TEXT, cents INTEGER)")
        db.executemany("INSERT INTO orders VALUES(?,?,?,?)", events)
        return dict(db.execute(
            "SELECT customer, SUM(cents) FROM orders WHERE pos < ? GROUP BY customer", (end,)
        ))


def differences(actual, expected):
    return {k: (actual.get(k), expected.get(k)) for k in sorted(actual.keys() | expected.keys())
            if actual.get(k) != expected.get(k)}


def verify(events, changes, resume, boundary=4, end=6):
    if any(type(x) is not int for x in (resume, boundary, end)) or not 0 <= resume <= end or not 0 <= boundary <= end:
        raise ValueError("Invalid input positions")
    if [row[0] for row in events] != list(range(end)):
        return "HOLD | incomplete input fixture"
    state = dict(changes)
    before = differences(state, replay(events, boundary))
    # Continue in isolation even on mismatch to illustrate the consequence.
    for _, _, customer, cents in events[resume:]:
        state[customer] = state.get(customer, 0) + cents
    expected = replay(events, end)
    after = differences(state, expected)
    verdict = "HOLD" if before or after or resume != boundary else "REVIEW"
    return (f"{verdict} | resume={resume} before={before} after={after} "
            f"totals={sum(state.values())}/{sum(expected.values())}")


def run(case):
    if case not in CASES:
        raise ValueError("Unknown case")
    changes = CHANGES
    if case == "compacted":
        changes = CHANGES[1:]
    elif case == "stale":
        changes = CHANGES[:2] + CHANGES[3:]
    elif case == "shifted":
        changes = (("Ada", 1600), ("Bo", 600), ("Cy", 300))
    events = INPUT[1:] if case == "incomplete" else INPUT
    return verify(events, changes, 5 if case == "ahead" else 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    selected = parser.parse_args().case
    for name in ([selected] if selected else CASES):
        print(name, "|", run(name))
