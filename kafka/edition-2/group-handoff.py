"""Chapter 028. Offline handoff for one partition with a known starting commit."""
import argparse

RECORDS = (40, 41, 42)
START, END = 40, 43


def handoff(done, outcome):
    """Model a stable log and no new effects after the supplied completion snapshot."""
    if outcome not in ("confirmed", "lost", "unknown"):
        raise ValueError("invalid handoff outcome")
    done = tuple(done)
    if any(type(offset) is not int or offset not in RECORDS for offset in done):
        raise ValueError("completed offsets must be 40, 41 or 42")
    done = set(done)
    safe = next((offset for offset in RECORDS if offset not in done), END)
    if outcome == "unknown":
        return None
    resume = safe if outcome == "confirmed" else START
    delivered = [offset for offset in RECORDS if offset >= resume]
    repeated = [offset for offset in delivered if offset in done]
    return resume, delivered, repeated


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outcome", choices=("confirmed", "lost", "unknown"))
    parser.add_argument("--done", nargs="*", type=int, default=[40, 41])
    args = parser.parse_args()
    try:
        result = handoff(args.done, args.outcome)
    except ValueError as error:
        parser.error(str(error))
    if result is None:
        print("Verify stored commit and durable work before choosing a position.")
    else:
        resume, delivered, repeated = result
        print(f"resume={resume} | delivered={delivered} | repeated={repeated}")
