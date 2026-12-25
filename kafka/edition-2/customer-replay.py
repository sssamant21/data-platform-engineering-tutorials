"""Chapter 022. Replay fixed, single-partition snapshots. No Kafka connection."""
HISTORY = (
    (0, "c1", "basic"),
    (1, "c2", "basic"),
    (2, "c3", "gold"),
    (3, "c1", "plus"),
    (4, "c2", None),
    (5, "c3", "plus"),
    (6, "c4", "basic"),
    (7, "c1", "gold"),
)
WITH_MARKER = HISTORY[4:]
AFTER_CLEANUP = HISTORY[5:]


def replay(records, *, snapshot=None, start=0):
    """Apply full replacements from a next-offset checkpoint to a private copy."""
    if type(start) is not int or start < 0:
        raise ValueError("invalid start position")
    view = {} if snapshot is None else dict(snapshot)
    previous = -1
    for offset, key, value in records:
        if type(offset) is not int or offset <= previous:
            raise ValueError("expected strictly increasing nonnegative offsets")
        if key is None:
            raise ValueError("missing customer key")
        previous = offset
        if offset < start:
            continue
        if value is None:
            view.pop(key, None)
        else:
            view[key] = value
    return view


if __name__ == "__main__":
    old = replay(HISTORY[:3])
    cases = [
        ("Full history", replay(HISTORY)),
        ("Resume with marker", replay(WITH_MARKER, snapshot=old, start=3)),
        ("Resume after cleanup", replay(AFTER_CLEANUP, snapshot=old, start=3)),
        ("Fresh after cleanup", replay(AFTER_CLEANUP)),
    ]
    for label, view in cases:
        print(label, "|", " ".join(f"{k}={v}" for k, v in sorted(view.items())))
