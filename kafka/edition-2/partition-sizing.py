"""Chapter 019. Offline sizing exercise using Chapter 009 routing fixtures."""
import argparse

HASHES = {"o42": 482837896, "o43": 2039326823,
          "o44": 1636714536, "o45": 560425057}


def positive(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def required(rate, capacity):
    return (rate + capacity - 1) // capacity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in [("peak", 8400), ("write", 2000), ("read", 1500),
                          ("current", 3), ("workers", 6), ("hot", 2100)]:
        parser.add_argument("--" + name, type=positive, default=default,
                            help="positive integer (default %(default)s)")
    args = parser.parse_args()
    if args.hot > args.peak:
        parser.error("hot key rate exceeds total peak")
    writes = required(args.peak, args.write)
    reads = required(args.peak, args.read)
    target = max(args.current, writes, reads)
    print(f"Write minimum {writes} | Read minimum {reads} | Candidate {target}")
    print(f"Current {args.current} -> Candidate {target}")
    for key, value in HASHES.items():
        print(f"{key}: {value % args.current} -> {value % target}")
    if args.workers < reads:
        print("HOLD: insufficient consumer workers")
    if args.hot > min(args.write, args.read):
        print("HOLD: one key exceeds at least one partition budget")
    print("Review distribution, ordering and offsets before any change.")


if __name__ == "__main__":
    main()
