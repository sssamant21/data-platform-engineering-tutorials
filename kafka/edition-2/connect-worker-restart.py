"""Chapter 079. Synthetic source restart, no Kafka connection."""
import argparse
from collections import Counter


def restart(saved, published, latest, first_retained):
    """The lab source uses contiguous IDs starting at 1 and saves the last ID."""
    if any(type(n) is not int for n in (saved, published, latest, first_retained)):
        raise ValueError("Use integer positions")
    if not (0 <= saved <= published <= latest <= 1000 and 1 <= first_retained <= latest + 1):
        raise ValueError("Check the lab sequence and retention boundary")
    if saved + 1 < first_retained:
        return None
    before = list(range(1, published + 1))
    after = list(range(saved + 1, latest + 1))
    counts = Counter(before + after)
    return after, sorted(k for k, count in counts.items() if count > 1)


def trace(case):
    saved = 5 if case == "flushed" else 3
    retained = 5 if case == "expired" else 1
    print(f"t=0   w2 stops | B saved={saved} published=5")
    print("t=10  w1 task 0 RUNNING | task 1 UNASSIGNED | A reaches 8")
    print("t=40  w2 rejoins | task 1 assigned to w2 | B source reaches 8")
    result = restart(saved, 5, 8, retained)
    if result is None:
        print("HOLD | required source history unavailable")
        return
    emitted, duplicates = result
    print("t=45  B emitted:", *emitted)
    print("B repeated IDs:", *(duplicates or ["none"]))
    print("t=50  B saved=8 | verify downstream effects")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["replay", "flushed", "expired"], default="replay")
    trace(parser.parse_args().case)
