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
    directories: dict[int, str]  # synthetic voter directory identities


def compare(first, last):
    for sample in (first, last):
        if not isinstance(sample.cluster, str) or not sample.cluster.strip():
            raise ValueError("missing cluster identity")
        offsets = sample.voters | sample.observers
        values = (sample.leader, sample.epoch, sample.high_watermark, *offsets, *offsets.values())
        if any(type(x) is not int or x < 0 for x in values):
            raise ValueError("expected nonnegative integer IDs, epochs and offsets")
        if sample.leader not in sample.voters or sample.voters.keys() & sample.observers.keys():
            raise ValueError("invalid leader or overlapping roles")
        ids = sample.directories
        if (not isinstance(ids, dict) or ids.keys() != sample.voters.keys()
                or any(type(k) is not int for k in ids)
                or any(not isinstance(d, str) or not d or d != d.strip() for d in ids.values())
                or len(set(ids.values())) != len(ids)):
            raise ValueError("verify voter directory identities")
        end = sample.voters[sample.leader]
        if not 0 <= sample.high_watermark <= end or sample.epoch < 0:
            raise ValueError("invalid boundary or epoch")
        if any(value > end for value in offsets.values()):
            raise ValueError("verify replica offsets before comparing")
    if first.cluster != last.cluster or first.voters.keys() != last.voters.keys():
        raise ValueError("cluster or voter set changed")
    if first.directories != last.directories:
        raise ValueError("voter directory changed, start a new comparison")
    if (first.leader, first.epoch) != (last.leader, last.epoch):
        raise ValueError("leadership changed, start a new comparison")
    if last.voters[last.leader] < first.voters[first.leader]:
        raise ValueError("leader end decreased in the same term")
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


DIRECTORIES = {101: "dir-a", 102: "dir-b", 103: "dir-c"}
A = Sample("lab", 101, 10, 199, {101: 200, 102: 180, 103: 199}, {104: 150}, DIRECTORIES.copy())
B = Sample("lab", 101, 10, 215, {101: 215, 102: 210, 103: 215}, {104: 175}, DIRECTORIES.copy())
C = Sample("lab", 101, 10, 220, {101: 220, 102: 220, 103: 220}, {104: 190}, DIRECTORIES.copy())

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=["progress", "caught", "stalled", "election", "replacement"])
    args = parser.parse_args()
    last = {"progress": B, "caught": C,
            "stalled": replace(B, voters={101: 215, 102: 180, 103: 215}),
            "replacement": replace(B, directories={**DIRECTORIES, 102: "dir-new"}),
            "election": replace(C, epoch=11)}[args.trial]
    try:
        for node, old, new, trend in compare(A, last):
            print(f"voter {node} | lag {old} -> {new} | {trend}")
    except ValueError as error:
        parser.error(str(error))
