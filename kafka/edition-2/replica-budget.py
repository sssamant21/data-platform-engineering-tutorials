"""Chapter 041. Offline movement estimate for the two proposed replica moves."""
import argparse

ZONES = {10: "A", 11: "B", 12: "C", 13: "B", 14: "C", 15: "A"}
# Per-replica GiB, original placement, proposed placement
MOVES = ((120, (10, 11, 12), (15, 11, 12)),
         (80, (10, 13, 14), (15, 13, 14)))


def movement(moves, zones):
    moves = tuple(moves)
    if len(moves) != 2:
        raise ValueError("expected both P0 and P2 moves")
    total = 0
    for size, old, new in moves:
        if type(size) is not int or size <= 0 or len(old) != 3 or len(new) != 3:
            raise ValueError("expected positive size and RF 3")
        for group in (old, new):
            if any(type(n) is not int or n < 0 for n in group):
                raise ValueError("expected nonnegative integer broker IDs")
            if not set(group) <= zones.keys() or {zones[n] for n in group} != {"A", "B", "C"}:
                raise ValueError("verify broker IDs and zone coverage")
        added = set(new) - set(old)
        if added != {15} or set(old) - set(new) != {10}:
            raise ValueError("expected only a move from 10 to 15")
        total += size
    # The two source assignments are distinct in this fixed teaching fixture.
    expected = {(10, 11, 12): 120, (10, 13, 14): 80}
    if {tuple(old): size for size, old, _ in moves} != expected:
        raise ValueError("source sizes and assignments must match P0 and P2")
    return total


def estimate(size, rate, growth, free, reserve, window):
    """GiB of disk, MiB/s rates and seconds. Round copy duration up."""
    if any(type(x) is not int for x in (size, rate, growth, free, reserve, window)):
        raise ValueError("use whole numbers")
    if min(size, rate, window) <= 0 or min(growth, free, reserve) < 0:
        raise ValueError("invalid capacity, rate or time")
    net = rate - growth
    if net <= 0:
        return None
    seconds = (size * 1024 + net - 1) // net
    needed = size * 1024 + growth * seconds
    peak = size * 1024 + growth * max(seconds, window)
    return seconds, needed, peak, peak <= (free - reserve) * 1024, seconds <= window


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default, unit in [("rate", 80, "MiB/s"), ("growth", 16, "MiB/s"),
                                ("free", 360, "GiB"), ("reserve", 60, "GiB"),
                                ("window", 3600, "seconds")]:
        parser.add_argument("--" + name, type=int, default=default, help=unit)
    args = parser.parse_args()
    try:
        size = movement(MOVES, ZONES)
        result = estimate(size, **vars(args))
    except ValueError as error:
        parser.error(str(error))
    print(f"Initial copy: {size} GiB")
    if result is None:
        print("HOLD: no net catch-up")
    else:
        seconds, needed, peak, fits, timely = result
        print(f"Catch-up: {seconds} s | destination: {needed / 1024:.2f} GiB")
        print(f"Budget through catch-up and window: {peak / 1024:.2f} GiB")
        print(f"Fits disk budget: {fits} | fits copy window: {timely}")
