"""Offline Managed Kafka capacity exercise. Prices and readings are fictional."""
from decimal import Decimal as D
from itertools import product
from typing import NamedTuple


class Broker(NamedTuple):
    out_mib: int       # topic byte_out_count converted to MiB for this interval
    cpu_seconds: int   # cpu/core_usage_time delta
    cores: int         # cpu/limit, constant throughout interval


BEFORE = {0: Broker(120, 42, 2), 1: Broker(120, 48, 2), 2: Broker(120, 42, 2)}
REPLAY = BEFORE | {1: Broker(600, 108, 2)}
LIMIT = 12
OTHER = 4


def summarize(rows, seconds=60):
    if (type(seconds) is not int or seconds < 1 or not isinstance(rows, dict)
            or any(type(k) is not int for k in rows) or set(rows) != {0, 1, 2}):
        raise ValueError("check interval and broker coverage")
    for b in rows.values():
        if (not isinstance(b, Broker) or any(type(v) is not int or v < 0 for v in b)
                or b.cores == 0 or b.cpu_seconds > seconds * b.cores):
            raise ValueError("invalid synthetic sample")
    sent = sum(b.out_mib for b in rows.values()) / seconds
    total = sum(b.cpu_seconds for b in rows.values())
    mean = 100 * total / (seconds * sum(b.cores for b in rows.values()))
    usage = {k: 100 * b.cpu_seconds / (seconds * b.cores) for k, b in rows.items()}
    busiest = max(usage, key=usage.get)
    return sent, mean, busiest, usage[busiest]


def quota_gap(target, other, limit):
    if any(type(n) is not int or n < 0 for n in (target, other, limit)) or target < 3:
        raise ValueError("invalid quota inputs")
    return max(0, other + target - limit)


def compute(cpu, ram):
    if type(cpu) is not int or cpu < 3 or type(ram) is not int or not cpu <= ram <= 8*cpu:
        raise ValueError("invalid compute inputs")
    dcu = D("0.6") * cpu + D("0.1") * ram
    return dcu, dcu * 720 * D("0.10")


if __name__ == "__main__":
    for label, rows, expected in [
        ("before", BEFORE, (6, 110/3, 1, 40)),
        ("replay", REPLAY, (14, 160/3, 1, 90)),
    ]:
        sent, mean, broker, peak = summarize(rows)
        if (sent, mean, broker, peak) != expected:
            raise AssertionError(label)
        print(f"{label} out={sent:.1f} MiB/s CPU={mean:.1f}% broker={broker} peak={peak:.1f}%")
    for cpu, ram, cost in [(6, 24, 432), (8, 32, 576), (9, 36, 648), (6, 36, D("518.40"))]:
        dcu, amount = compute(cpu, ram)
        if amount != cost:
            raise AssertionError((cpu, ram))
        gap = quota_gap(cpu, OTHER, LIMIT)
        print(f"{cpu}/{ram} DCU={dcu} USD={amount:.2f} shortfall={gap}")
    count = 0
    for cpu, other, delta in product(range(3, 13), (0, 4, 8), (-1, 0, 1)):
        if quota_gap(cpu, other, cpu + other + delta) != max(0, -delta):
            raise AssertionError((cpu, other, delta))
        count += 1
    invalid = [lambda: summarize({}), lambda: summarize(BEFORE, 0),
               lambda: summarize(REPLAY | {1: Broker(600, 121, 2)}),
               lambda: compute(6, 49), lambda: compute(6, 5),
               lambda: quota_gap(9, -1, 12)]
    for check in invalid:
        try:
            check()
        except ValueError:
            continue
        raise AssertionError("invalid case accepted")
    print(f"PASS {count} quota checks and {len(invalid)} invalid inputs")
