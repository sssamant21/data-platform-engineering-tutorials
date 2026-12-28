"""Chapter 032. Replay simplified metadata changes from a fixed snapshot."""
import argparse

START, SNAP_EPOCH = 120, 7
IMAGE = {"orders.leader": 201, "orders.retention.ms": 86400000}
# Synthetic offset, metadata leader epoch, field, replacement value.
TAIL = (
    (120, 8, None, None),  # Leadership marker, no topic field changes.
    (121, 8, "orders.leader", 202),
    (122, 8, "orders.retention.ms", 172800000),
    (123, 8, "orders.leader", 201),
    (124, 8, "orders.retention.ms", 3600000),
)


def rebuild(records, committed_end):
    """Apply only a contiguous committed prefix of this teaching fixture."""
    if type(committed_end) is not int or not START <= committed_end <= START + len(records):
        raise ValueError("committed end outside the supplied range")
    image = IMAGE.copy()
    epoch = SNAP_EPOCH
    for expected in range(START, committed_end):
        offset, term, key, value = records[expected - START]
        if type(offset) is not int or type(term) is not int:
            raise ValueError("expected integer offset and epoch")
        if offset != expected:
            raise ValueError(f"expected offset {expected}, found {offset}")
        if term < epoch:
            raise ValueError(f"epoch decreased at {offset}")
        epoch = term
        if key is None:
            if value is not None:
                raise ValueError("unexpected marker payload")
        elif key not in IMAGE or type(value) is not int or value < -1:
            raise ValueError("invalid field or value in the two-field trace")
        else:
            image[key] = value
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=int, default=124, help="exclusive committed boundary")
    parser.add_argument("--fault", choices=["gap", "epoch"])
    args = parser.parse_args()
    records = list(TAIL)
    if args.fault == "gap":
        del records[2]
    elif args.fault == "epoch":
        records[2] = (122, 7, "orders.retention.ms", 172800000)
    try:
        state = rebuild(records, args.end)
    except ValueError as error:
        parser.error(str(error))
    print(f"snapshot end={START} epoch={SNAP_EPOCH}")
    print(f"applied={list(range(START, args.end))}")
    print(f"orders leader={state['orders.leader']} retention.ms={state['orders.retention.ms']}")
