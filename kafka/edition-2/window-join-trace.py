"""Chapter 088. One synthetic aggregate processor and a join eligibility check."""
import argparse

# Seconds after 10:00 UTC, integer cents, in processing order.
ORDERS = ((60, 1000), (299, 2000), (300, 500), (240, 700), (420, 900), (250, 300))
PAYMENTS = (("p1", "o7", 180), ("p2", "o7", 420), ("p3", "o7", 421), ("p4", "o8", 300))


def check_number(value):
    if type(value) is not int or value < 0:
        raise ValueError("Use nonnegative whole seconds or cents")


def aggregate(records, grace):
    check_number(grace)
    totals, trace = {}, []
    observed = -1
    for ts, cents in records:
        check_number(ts)
        check_number(cents)
        if cents > 2**63 - 1:
            raise OverflowError("Amount exceeds signed long")
        observed = max(observed, ts)
        start = (ts // 300) * 300
        accepted = observed < start + 300 + grace
        if accepted:
            total = totals.get(start, 0) + cents
            if total > 2**63 - 1:
                raise OverflowError("Window total exceeds signed long")
            totals[start] = total
        trace.append((ts, observed, start, accepted))
    return totals, trace


def eligible(order_key, order_ts, payment_key, payment_ts, before=120):
    check_number(before)
    check_number(order_ts)
    check_number(payment_ts)
    if any(not isinstance(key, str) or not key.strip() for key in (order_key, payment_key)):
        return False
    return order_key == payment_key and -before <= payment_ts - order_ts <= 120


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grace", type=int, default=120)
    args = parser.parse_args()
    totals, trace = aggregate(ORDERS, args.grace)
    for ts, observed, start, accepted in trace:
        print(f"event={ts} observed={observed} start={start}", "ADD" if accepted else "LATE")
    print("cents by window start:", totals)
    print("eligible payments:", [p for p, key, ts in PAYMENTS if eligible("o7", 300, key, ts)])
