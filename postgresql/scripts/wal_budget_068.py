"""Scenario arithmetic for valid, protected slots. Inputs in bytes and seconds."""
from math import isfinite


def estimate(start, end, seconds, reset_before, reset_after, outage,
             safe_bytes, free_bytes, reserve, disk_growth):
    values = (start, end, seconds, outage, free_bytes, reserve, disk_growth)
    if safe_bytes is not None:
        values += (safe_bytes,)
    if any(not isfinite(x) or x < 0 for x in values):
        raise ValueError("Expected finite nonnegative inputs")
    if not reset_before or reset_before != reset_after or end < start or not seconds:
        raise ValueError("Incomparable samples")
    rate = (end - start) / seconds
    usable = max(0, free_bytes - reserve)

    def window(budget, speed):
        if budget == 0:
            return 0
        return budget / speed if budget is not None and speed else None

    return dict(wal_bytes_per_second=rate, backlog_bytes=rate * outage,
                slot_seconds=window(safe_bytes, rate),
                disk_seconds=window(usable, disk_growth))


if __name__ == "__main__":
    mib = 1024 ** 2
    print(estimate(0, 480*mib, 60, "same", "same", 900,
                   2400*mib, 6000*mib, 1200*mib, 4*mib))
