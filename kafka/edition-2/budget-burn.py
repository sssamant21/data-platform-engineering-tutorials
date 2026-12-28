"""Score exact synthetic deadline counts, without contacting Prometheus."""
from fractions import Fraction as F

# From shortest to longest window. Each pair is (eligible, late).
TOTALS = (5000, 30000, 60000, 360000)
CASES = {
    "spike": (90, 480, 960, 1440),
    "sustained": (35, 210, 420, 2520),
    "subsiding": (5, 300, 960, 1440),
    "boundary": (72, 432, 864, 2160),
}


def assess(windows):
    if len(windows) != 4:
        raise ValueError("Expected 5m, 30m, 1h and 6h")
    prev_n = prev_bad = 0
    burns = []
    for n, bad in windows:
        if type(n) is not int or type(bad) is not int:
            raise ValueError("Use integer event counts")
        if not 0 <= bad - prev_bad <= n - prev_n:
            raise ValueError("Inconsistent nested counts")
        burns.append(F(1000 * bad, n) if n else None)
        prev_n, prev_bad = n, bad
    short, half, hour, six = burns
    fast = short is not None and min(short, hour) > F("14.4")
    slow = half is not None and min(half, six) > 6
    if fast or slow:
        status = "PAGE"
    elif not prev_n:
        status = "NO TRAFFIC"
    elif None in burns:
        status = "PARTIAL"
    else:
        status = "NO PAGE"
    return burns, status


if __name__ == "__main__":
    print("case | 5m 30m 1h 6h | decision")
    for name, late in CASES.items():
        burns, status = assess(list(zip(TOTALS, late)))
        print(name, "|", *(f"{float(x):g}" for x in burns), "|", status)
