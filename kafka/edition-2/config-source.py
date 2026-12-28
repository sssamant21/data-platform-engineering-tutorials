"""Offline precedence worksheet for Kafka 4.1 num.io.threads only."""
from argparse import ArgumentParser

SOURCES = ("DYNAMIC_BROKER_CONFIG", "DYNAMIC_DEFAULT_BROKER_CONFIG",
           "STATIC_BROKER_CONFIG", "DEFAULT_CONFIG")


def effective(local, cluster, static):
    layers = (local, cluster, static, 8)
    if any(v is not None and (type(v) is not int or v < 1) for v in layers):
        raise ValueError("Thread counts must be positive integers")
    return next((value, source) for value, source in zip(layers, SOURCES)
                if value is not None)


def resize_allowed(current, proposed):
    if any(type(x) is not int or x < 1 for x in (current, proposed)):
        raise ValueError("Use positive whole thread counts")
    return max(1, current // 2) <= proposed <= 2 * current


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=14)
    parser.add_argument("--later-default", type=int, default=10)
    args = parser.parse_args()
    if min(args.target, args.later_default) < 1:
        parser.error("Thread counts must be positive")
    for broker, local, static in [(10, 12, 8), (11, None, 8), (12, None, None)]:
        value, source = effective(local, 10, static)
        print(f"broker {broker}: {value} from {source}")
    before = effective(None, 10, 8)
    print(f"broker 11 proposal: {before[0]} -> {args.target}")
    if not resize_allowed(before[0], args.target):
        print("HOLD: outside the initial 10-thread resize range")
        return
    fallback = effective(None, args.later_default, 8)
    print(f"after removing proposed override: {fallback[0]} from {fallback[1]}")
    if not resize_allowed(args.target, fallback[0]):
        print("HOLD: direct return to inherited size outside resize range")
    elif fallback != before:
        print("HOLD: inherited setting changed")
    else:
        print("Original value and source would return")


if __name__ == "__main__":
    main()
