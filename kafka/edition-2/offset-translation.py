"""Kafka 4.1.2 teaching model. No Kafka access and no offset changes."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Sync:
    source: int
    target: int


def translate(commit, selected, loaded=True):
    """Model one already-selected OffsetSyncStore mapping, not its selection."""
    if type(commit) is not int or commit < 0 or type(loaded) is not bool:
        raise ValueError("Check source commit and initial read state")
    if selected is not None:
        if not isinstance(selected, Sync) or any(
            type(v) is not int or v < 0 for v in (selected.source, selected.target)
        ):
            raise ValueError("Check the offset mapping")
    if not loaded or selected is None or selected.source > commit:
        return None
    return selected.target + int(commit > selected.source)


# A complete synthetic retained target interval [40, 46).
EVENTS = {40: "e0", 41: "e1", 42: "e2", 43: "e3", 44: "e4", 45: "e5"}
APPLIED = {"e0", "e1", "e2", "e3"}


def review(start):
    if start is None:
        return "HOLD: no usable translation"
    if type(start) is not int or not 40 <= start <= 46:
        return "HOLD: outside retained range"
    replay = [event for offset, event in EVENTS.items() if offset >= start and event in APPLIED]
    skip = [event for offset, event in EVENTS.items() if offset < start and event not in APPLIED]
    return f"start={start} replay={','.join(replay) or '-'} skipped={','.join(skip) or '-'}"


if __name__ == "__main__":
    for label, pair, loaded in [
        ("exact", Sync(104, 44), True),
        ("older", Sync(100, 40), True),
        ("ahead", Sync(105, 45), True),
        ("missing", None, True),
        ("loading", Sync(104, 44), False),
    ]:
        print(label, "|", review(translate(104, pair, loaded)))
    print("existing target commit |", review(45))
    print("copied source number |", review(104))
