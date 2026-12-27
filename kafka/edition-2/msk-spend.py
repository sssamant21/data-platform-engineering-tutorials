"""Chapter 100. Synthetic one-minute averages and fictional USD rates."""
from decimal import Decimal as D
from typing import NamedTuple


class Broker(NamedTuple):
    inbound: int     # bytes/s from clients
    outbound: int    # bytes/s to clients
    user: int        # percent
    system: int      # percent
    disk: int        # percent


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
    if set(rows) != {1, 2, 3}:
        raise ValueError("incomplete or unexpected broker inventory")
    cpu = {}
    for key, b in rows.items():
        if (not isinstance(b, Broker) or any(type(v) is not int or v < 0 for v in b)
                or b.disk > 100 or b.user + b.system > 100):
            raise ValueError("invalid synthetic observation")
        cpu[key] = b.user + b.system
    incoming = sum(b.inbound for b in rows.values()) / MIB
    outgoing = sum(b.outbound for b in rows.values()) / MIB
    busiest = max(cpu, key=cpu.get)
    return incoming, outgoing, sum(cpu.values()) / 3, busiest, cpu[busiest]


def subtotal(brokers, rate, storage, hours=720):
    # Full month at a constant provisioned amount per broker.
    if any(type(v) is not int or v <= 0 for v in (brokers, storage, hours)):
        raise ValueError("positive whole inputs required")
    if not rate.is_finite() or rate < 0:
        raise ValueError("invalid hourly rate")
    return brokers * (hours * rate + storage * D("0.10"))


def checks():
    expected = [
        (summarize(BEFORE), (2.5, 2.5, 101 / 3, 1, 36)),
        (summarize(DURING), (2.5, 6.5, 142 / 3, 2, 74)),
        (subtotal(3, D("0.20"), 700), 642),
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
