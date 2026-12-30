"""Offline Chapter 025 exercise. Times are ideal readiness times in milliseconds."""
import argparse

# (time admitted to the accumulator, partition, event ID)
EVENTS = ((0, 1, "e1"), (1, 2, "e2"), (2, 1, "e3"),
          (3, 1, "e4"), (7, 2, "e5"), (8, 1, "e6"))


def ready(events, linger=5, capacity=3):
    """Equal-sized slots. At a tie, expire the previous batch before admission."""
    if type(linger) is not int or type(capacity) is not int or linger < 0 or capacity < 1:
        raise ValueError("invalid linger or capacity")
    pending = {}
    result = []
    previous = 0
    for time, partition, event in events:
        if type(time) is not int or type(partition) is not int or time < previous or partition < 0:
            raise ValueError("expected ordered times and nonnegative partitions")
        previous = time
        if partition in pending and pending[partition][0] <= time:
            deadline, batch = pending.pop(partition)
            result.append((deadline, partition, "timer", tuple(batch)))
        deadline, batch = pending.setdefault(partition, (time + linger, []))
        batch.append(event)
        if len(batch) == capacity:
            result.append((time, partition, "full", tuple(batch)))
            del pending[partition]
    for partition, (deadline, batch) in pending.items():
        result.append((deadline, partition, "timer", tuple(batch)))
    return sorted(result, key=lambda row: row[:2])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linger", type=int, default=5, help="milliseconds")
    parser.add_argument("--slots", type=int, default=3, help="equal-sized records per batch")
    args = parser.parse_args()
    try:
        rows = ready(EVENTS, args.linger, args.slots)
    except ValueError as error:
        parser.error(str(error))
    for time, partition, reason, batch in rows:
        print(f"{time} ms | P{partition} | {reason} | {','.join(batch)}")
