"""Chapter 034. Compare synthetic metadata samples, not raw Kafka CLI output."""
import argparse
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Sample:
    cluster: str
    leader: int
    epoch: int
    high_watermark: int
    voters: dict[int, int]  # node ID -> metadata log end offset
    observers: dict[int, int]


def compare(first, last):
    for sample in (first, last):
        if sample.leader not in sample.voters or sample.voters.keys() & sample.observers.keys():
            raise ValueError("invalid leader or overlapping roles")
        end = sample.voters[sample.leader]
        if not 0 <= sample.high_watermark <= end or sample.epoch < 0:
            raise ValueError("invalid boundary or epoch")
        if any(not 0 <= value <= end for value in sample.voters.values()):
            raise ValueError("verify voter offsets before comparing")
    if first.cluster != last.cluster or first.voters.keys() != last.voters.keys():
        raise ValueError("cluster or voter set changed")
    if (first.leader, first.epoch) != (last.leader, last.epoch):
        raise ValueError("leadership changed, start a new comparison")
    if last.high_watermark < first.high_watermark:
        raise ValueError("recheck decreasing high watermark")
    rows = []
    for node in sorted(set(first.voters) - {first.leader}):
        old = first.voters[first.leader] - first.voters[node]
        new = last.voters[last.leader] - last.voters[node]
        trend = ("level with leader" if new == 0 else "closing" if new < old
                 else "growing" if new > old else "unchanged gap")
        rows.append((node, old, new, trend))
    return rows


A = Sample("lab", 101, 10, 198, {101: 200, 102: 180, 103: 199}, {104: 150})
B = Sample("lab", 101, 10, 214, {101: 215, 102: 210, 103: 215}, {104: 175})
C = Sample("lab", 101, 10, 220, {101: 220, 102: 220, 103: 220}, {104: 190})

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=["progress", "caught", "stalled", "election"])
    args = parser.parse_args()
    last = {"progress": B, "caught": C,
            "stalled": replace(B, voters={101: 215, 102: 180, 103: 215}),
            "election": replace(C, epoch=11)}[args.trial]
    try:
        for node, old, new, trend in compare(A, last):
            print(f"voter {node} | lag {old} -> {new} | {trend}")
    except ValueError as error:
        parser.error(str(error))
