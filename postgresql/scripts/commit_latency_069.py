"""Read one reviewed, successful COMMIT latency in milliseconds per line."""
import math
import sys


def summarize(samples):
    values = sorted(float(v) for v in samples)
    n = len(values)
    if not n or any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("Expected finite nonnegative COMMIT timings")
    result = {"sample_count": n}
    for p in (50, 95, 99):
        rank = (p*n + 99)//100
        result[f"p{p}_commit_ms"] = values[rank-1]
    return result


if __name__ == "__main__":
    print(summarize(sys.stdin))
