"""Chapter 023. Classify a single fetch position in a synthetic snapshot."""
import argparse

START, LOCAL, END = 100, 300, 500


def classify(position, fault="none"):
    if type(position) is not int or position < 0:
        raise ValueError("use a nonnegative integer offset")
    if fault not in ("none", "metadata", "storage"):
        raise ValueError("unknown remote fault")
    if position < START or position > END:
        return "OUT OF RANGE"
    if position == END:
        return "AT END"
    if position >= LOCAL:
        return "LOCAL"
    if fault == "metadata":
        return "REMOTE METADATA UNAVAILABLE"
    if fault == "storage":
        return "REMOTE DATA UNAVAILABLE"
    return "REMOTE"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("positions", nargs="+", type=int)
    parser.add_argument("--fault", choices=("none", "metadata", "storage"), default="none")
    args = parser.parse_args()
    for position in args.positions:
        if position < 0:
            parser.error("offsets must be nonnegative")
        print(position, "|", classify(position, args.fault))
