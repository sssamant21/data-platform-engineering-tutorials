"""Chapter 049 synthetic arithmetic worksheet. No Kafka traffic."""
from fractions import Fraction

# Each row gives phase, seconds, events/s, (ack ms, end-to-end ms, count).
PHASES = [
    ("steady", 300, 10000, [(12, 55, 2970000), (36, 180, 30000)]),
    ("burst", 60, 30000, [(20, 95, 1764000), (48, 310, 36000)]),
    ("recovery", 120, 10000, [(14, 65, 1194000), (30, 160, 6000)]),
]
SIZES = [(1024, 80), (4096, 15), (16384, 5)]


def payload_bytes(n, sizes):
    if type(n) is not int or n <= 0 or not sizes:
        raise ValueError("Invalid event count or mix")
    if any(type(x) is not int or x <= 0 for pair in sizes for x in pair):
        raise ValueError("Expected positive integer bytes and percentages")
    if sum(p for _, p in sizes) != 100 or any(n*p % 100 for _, p in sizes):
        raise ValueError("Mix must total 100% with whole events per class")
    return sum(size * (n*p // 100) for size, p in sizes)


def p99(pairs):
    """Nearest rank on exact values with frequencies, not bucket midpoints."""
    if not pairs or any(type(ms) is not int or ms < 0 or type(k) is not int
                        or k <= 0 for ms, k in pairs):
        raise ValueError("Invalid latency or count")
    rank = (99 * sum(k for _, k in pairs) + 99) // 100
    for ms, k in sorted(pairs):
        rank -= k
        if rank <= 0:
            return ms
    raise ValueError("No rank")


def score(rows, expected):
    if type(expected) is not int or expected <= 0:
        raise ValueError("Expected a positive integer event count")
    rows = tuple(rows)
    if sum(k for _, _, k in rows) != expected:
        raise ValueError("Observation count differs from schedule")
    ack = p99([(a, k) for a, _, k in rows])
    end = p99([(e, k) for _, e, k in rows])
    return ack, end, "PASS" if ack <= 50 and end <= 200 else "HOLD"


def main():
    combined = []
    total = 0
    failed = []
    for name, seconds, rate, rows in PHASES:
        n = seconds * rate
        mib = Fraction(payload_bytes(n, SIZES), seconds * 2**20)
        ack, end, result = score(rows, n)
        print(f"{name}: {n} events | {float(mib):.2f} MiB/s | p99 {ack}/{end} ms | {result}")
        if result == "HOLD":
            failed.append(name)
        combined.extend(rows)
        total += n
    ack, end, result = score(combined, total)
    print(f"pooled: {total} events | p99 {ack}/{end} ms | {result} (diagnostic only)")
    if failed:
        print("Phase decision: HOLD | failed latency limits: " + ", ".join(failed))
    else:
        print("Phase latency limits met | verify generator timing and delivery separately")


if __name__ == "__main__":
    main()
