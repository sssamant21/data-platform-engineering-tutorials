"""Chapter 100. Synthetic one-minute averages and fictional USD rates."""
from decimal import Decimal as D
from typing import NamedTuple
from math import isfinite


class Broker(NamedTuple):
    inbound: float   # bytes/s from clients
    outbound: float  # bytes/s to clients
    user: float      # percent
    system: float    # percent
    disk: float      # percent


MIB = 2**20
BEFORE = {
    1: Broker(MIB, MIB, 30, 6, 55),
    2: Broker(MIB, MIB, 29, 6, 56),
    3: Broker(MIB // 2, MIB // 2, 25, 5, 54),
}
DURING = {
    1: Broker(MIB, MIB, 31, 6, 55),
    2: Broker(MIB, 5 * MIB, 65, 9, 56),
    3: Broker(MIB // 2, MIB // 2, 26, 5, 54),
}


def summarize(rows):
    if not isinstance(rows, dict) or any(type(k) is not int for k in rows) or set(rows) != {1, 2, 3}:
        raise ValueError("incomplete or unexpected broker inventory")
    cpu = {}
    for key, b in rows.items():
        if (not isinstance(b, Broker) or any(
                type(v) not in (int, float) or v < 0 or (type(v) is float and not isfinite(v))
                for v in b)
                or b.disk > 100 or b.user + b.system > 100):
            raise ValueError("invalid synthetic observation")
        cpu[key] = b.user + b.system
    incoming = sum(b.inbound for b in rows.values()) / MIB
    outgoing = sum(b.outbound for b in rows.values()) / MIB
    if not isfinite(incoming) or not isfinite(outgoing):
        raise ValueError("invalid aggregate rate")
    busiest = max(cpu, key=cpu.get)
    return incoming, outgoing, sum(cpu.values()) / 3, busiest, cpu[busiest]


def monthly_cost(brokers, rate, periods, hours=720):
    """One month, fixed broker count and hourly rate, variable provisioned GB."""
    if any(type(v) is not int or v <= 0 for v in (brokers, hours)):
        raise ValueError("positive whole inputs required")
    if not isinstance(rate, D) or not rate.is_finite() or rate < 0:
        raise ValueError("invalid hourly rate")
    elapsed = gb_hours = 0
    for duration, storage in periods:
        if any(type(v) is not int or v <= 0 for v in (duration, storage)):
            raise ValueError("positive whole hours and GB required")
        elapsed += duration
        gb_hours += duration * storage
    if elapsed != hours:
        raise ValueError("periods must cover the billing month")
    return brokers * (hours * rate + gb_hours * D("0.10") / hours)


def subtotal(brokers, rate, storage, hours=720):
    return monthly_cost(brokers, rate, [(hours, storage)], hours)


def checks():
    expected = [
        (summarize(BEFORE), (2.5, 2.5, 101 / 3, 1, 36)),
        (summarize(DURING), (2.5, 6.5, 142 / 3, 2, 74)),
        (subtotal(3, D("0.20"), 700), 642),
        (monthly_cost(3, D("0.20"), [(360, 700), (360, 800)]), 657),
        (subtotal(3, D("0.35"), 700), 966),
        (subtotal(6, D("0.20"), 700), 1284),
        (subtotal(3, D("0.20"), 800), 672),
        (subtotal(3, D("0.20"), 700, 744), D("656.40")),
    ]
    for actual, wanted in expected:
        if actual != wanted:
            raise AssertionError((actual, wanted))
    invalid = [
        lambda: summarize({1: BEFORE[1], 3: BEFORE[3]}),
        lambda: summarize(BEFORE | {4: BEFORE[1]}),
        lambda: summarize(BEFORE | {1: BEFORE[1]._replace(inbound=-1)}),
        lambda: summarize(BEFORE | {2: BEFORE[2]._replace(user=99)}),
        lambda: summarize(BEFORE | {3: BEFORE[3]._replace(disk=101)}),
        lambda: monthly_cost(3, D("0.20"), [(359, 700), (360, 800)]),
        lambda: monthly_cost(3, D("0.20"), [(361, 700), (360, 800)]),
        lambda: subtotal(0, D("0.20"), 700),
        lambda: subtotal(3, D("-0.20"), 700),
        lambda: subtotal(3, D("0.20"), 0),
    ]
    for test in invalid:
        try:
            test()
        except ValueError:
            continue
        raise AssertionError("invalid input accepted")
    print(f"PASS {len(expected)} results and {len(invalid)} invalid inputs")


if __name__ == "__main__":
    checks()
    for name, rows in [("before", BEFORE), ("during", DURING)]:
        received, sent, mean, broker, peak = summarize(rows)
        print(f"{name}: in={received:.1f} out={sent:.1f} mean={mean:.1f}% "
              f"busiest={broker} cpu={peak}%")
    for name, count, price, gb in [
        ("current", 3, "0.20", 700), ("larger", 3, "0.35", 700),
        ("more", 6, "0.20", 700), ("storage", 3, "0.20", 800),
    ]:
        print(f"{name}: USD {subtotal(count, D(price), gb):.2f}")
    halfway = monthly_cost(3, D("0.20"), [(360, 700), (360, 800)])
    print(f"halfway: USD {halfway:.2f}")
