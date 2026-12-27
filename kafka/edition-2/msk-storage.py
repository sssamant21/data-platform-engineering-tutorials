"""Offline MSK Standard storage exercise. No AWS calls or provisioning."""
from fractions import Fraction
from math import ceil

# Exactly three brokers, replication factor three, all logs on local storage.
# Each broker therefore has one copy of every orders partition.
EXTRA_GIB = 40
TARGET = Fraction(7, 10)


def size(rate_kib_s, hours, volume_gib):
    """Return exact per-broker amounts and the minimum whole GiB volume."""
    if any(type(x) is not int or x <= 0 for x in (rate_kib_s, hours, volume_gib)):
        raise ValueError("positive whole numbers required")
    payload = Fraction(rate_kib_s * hours * 3600, 1024 ** 2)
    footprint = payload + EXTRA_GIB
    minimum = ceil(footprint / TARGET)
    margin = volume_gib * TARGET - footprint
    return payload, minimum, margin


def tests():
    count = 0
    for rate in (1024, 2048, 2560, 3072, 4096):
        for hours in (24, 48, 60, 72):
            _, minimum, _ = size(rate, hours, 600)
            # Independent comparison in bytes, including the 70% ceiling.
            required = rate * 1024 * 3600 * hours + EXTRA_GIB * 2**30
            for volume in (minimum - 1, minimum, minimum + 1):
                fits = 7 * volume * 2**30 >= 10 * required
                margin = size(rate, hours, volume)[2]
                if fits != (margin >= 0) or fits != (volume >= minimum):
                    raise AssertionError((rate, hours, volume))
                count += 1
    invalid = [(0, 48, 600), (2048, -1, 600), (2048, 48, 0),
               (True, 48, 600), (2048, 48.5, 600), (2048, 48, None)]
    for args in invalid:
        try:
            size(*args)
        except ValueError:
            continue
        raise AssertionError(args)
    print(f"PASS {count} boundary checks and {len(invalid)} invalid inputs")


if __name__ == "__main__":
    tests()
    for case, rate, hours, volume in [
        ("baseline", 2048, 48, 600),
        ("growth", 2560, 48, 600),
        ("revised", 2560, 48, 700),
        ("longer", 2560, 60, 700),
    ]:
        payload, minimum, margin = size(rate, hours, volume)
        decision = "FITS" if margin >= 0 else "HOLD"
        print(f"{case}: payload={float(payload):.3f} minimum={minimum} "
              f"margin={float(margin):+.3f} {decision}")
