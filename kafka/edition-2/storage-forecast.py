"""Offline sizing for one replacement broker. All prices are fictional."""
import argparse
from fractions import Fraction as F
from math import ceil


def forecast(daily=1024, days=7, brokers=6, rf=3, reserve=25, copy=160, growth=8):
    if any(type(x) is not int for x in (daily, days, brokers, rf, reserve, copy, growth)):
        raise ValueError("Use whole numbers")
    if min(daily, days, copy) <= 0 or not 2 <= rf <= brokers:
        raise ValueError("Use positive inputs and 2 <= replication factor <= brokers")
    if not 0 <= reserve < 100 or growth < 0 or copy <= growth:
        raise ValueError("Check reserve and require copy rate above incoming rate")
    replicated = daily * days * rf
    largest = min(F(daily * days), F(replicated, brokers) * F(120, 100))
    usable = F(100 - reserve, 100)
    overhead = F(110, 100)

    def provision(log_gib):
        return 100 * ceil(log_gib * overhead / usable / 100)

    seconds = largest * 1024 / (copy - growth)
    transfer = seconds * copy / 1024
    disk = provision(transfer)
    compute = brokers * 720 * F("0.50")
    storage = brokers * disk * F("0.08")
    network = 6000 * F("0.01")
    return replicated, largest, provision(largest), seconds, transfer, disk, compute + storage + network


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default, unit in [
        ("daily", 1024, "GiB/day before replication"),
        ("days", 7, "retention days"), ("brokers", 6, "broker count"),
        ("rf", 3, "replica count"), ("reserve", 25, "free percent"),
        ("copy", 160, "gross rebuild MiB/s"), ("growth", 8, "incoming MiB/s for lost replicas"),
    ]:
        parser.add_argument("--" + name, type=int, default=default,
                            help=unit + " (default %(default)s)")
    try:
        total, lost, steady, seconds, traffic, disk, cost = forecast(**vars(parser.parse_args()))
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Replicated log: {total} GiB | largest broker: {float(lost):.2f} GiB")
    print(f"Steady volume: {steady} GiB | rebuild volume: {disk} GiB per broker")
    print(f"Rebuild: {float(seconds/3600):.2f} h | incoming replica data: {float(traffic):.2f} GiB")
    print("Four-hour copy target:", "PASS" if seconds <= 14400 else "HOLD")
    print(f"Monthly subtotal: USD {float(cost):,.2f}")


if __name__ == "__main__":
    main()
