"""Chapter 024. Compare next offsets for one verified, contiguous partition."""
import argparse


def audit(start, end, durable, committed):
    """Use a stable end shared by all readers. Intervals exclude the upper bound."""
    if any(type(v) is not int or v < 0 for v in (start, end, durable, committed)):
        raise ValueError("expected nonnegative integers")
    if start > end or durable > end or committed > end:
        raise ValueError("inconsistent bounds or checkpoint beyond end")
    if min(durable, committed) < start:
        return "STOP | checkpoint below retained start"
    if durable == committed:
        return "ALIGNED | verify business outcomes separately"
    low, high = sorted((durable, committed))
    risk = "SKIP RISK" if committed > durable else "REPEAT RISK"
    return f"{risk} | offsets [{low}, {high}) | {high - low} positions"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("start", "end", "durable", "committed"):
        parser.add_argument(field, type=int)
    args = parser.parse_args()
    try:
        print(audit(**vars(args)))
    except ValueError as error:
        parser.error(str(error))
