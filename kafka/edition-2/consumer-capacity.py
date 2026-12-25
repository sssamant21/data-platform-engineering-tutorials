"""Offline fluid model. One topic, one group, fixed round-robin assignments."""
from fractions import Fraction


def model(burst, recovery, members, service_us=250, seconds=60):
    if not burst or len(burst) != len(recovery):
        raise ValueError("Need matching nonempty partition lists")
    if any(type(x) is not int or x <= 0 for x in (members, service_us, seconds)):
        raise ValueError("Use positive whole members, microseconds and seconds")
    for rate in (*burst, *recovery):
        if type(rate) not in (int, Fraction) or rate < 0:
            raise ValueError("Use nonnegative integer or Fraction rates")
    active = min(members, len(burst))
    capacity = Fraction(1_000_000, service_us)
    backlog = Fraction(0)
    drain = Fraction(0)
    for i in range(active):
        peak = sum(burst[i::members])
        base = sum(recovery[i::members])
        pending = max(0, peak - capacity) * seconds
        backlog += pending
        if base > capacity or (pending and base == capacity):
            drain = None
        elif pending and drain is not None:
            drain = max(drain, pending / (capacity - base))
    return active, members - active, backlog, drain


def main():
    even = ([2500] * 12, [Fraction(10000, 12)] * 12)
    skew = ([8000] + [2000] * 11, [1200] + [800] * 11)
    print("load members active idle backlog drain_s")
    for name, rates in [("even", even), ("skew", skew)]:
        for members in (3, 6, 12, 16):
            active, idle, backlog, drain = model(*rates, members)
            time = "unstable" if drain is None else f"{float(drain):.2f}"
            print(name, members, active, idle, backlog, time)


if __name__ == "__main__":
    main()
