"""Offline Chapter 020 worksheet. No broker connections or election simulation."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Snapshot:
    replicas: tuple[int, ...]
    isr: frozenset[int]
    leader: int | None
    minimum: int = 2

    def __post_init__(self):
        assigned = set(self.replicas)
        if not assigned or len(assigned) != len(self.replicas):
            raise ValueError("expected distinct assigned brokers")
        if any(type(n) is not int or n < 0 for n in (*self.replicas, *self.isr)):
            raise ValueError("expected nonnegative integer broker IDs")
        if type(self.minimum) is not int or self.minimum < 1 or not self.isr <= assigned:
            raise ValueError("invalid minimum or ISR")
        if self.leader is not None and (type(self.leader) is not int or self.leader not in self.isr):
            raise ValueError("the active leader must be in the ISR")

    def predict(self, acks="all"):
        if acks not in ("all", "1", "0"):
            raise ValueError("use all, 1 or 0")
        if self.leader is None:
            return "NO LEADER"
        if acks == "0":
            return "NO BROKER REPLY REQUESTED"
        if acks == "1":
            return "LOCAL ACK POSSIBLE"
        # Kafka 4.1.2 Partition.effectiveMinIsr, without reassignment.
        if len(self.isr) < min(self.minimum, len(self.replicas)):
            return "BELOW MINIMUM"
        return f"WAIT FOR {len(self.isr)} ISR MEMBERS"

    def survivors(self, offline):
        """Count remaining in-sync copies before further membership changes."""
        return len(self.isr.difference(offline))


ZONES = {"A": {1, 2}, "B": {3}, "C": {4}}
PARTITIONS = (
    Snapshot((1, 3, 4), frozenset({1, 3, 4}), 1),
    Snapshot((3, 1, 2), frozenset({3, 1, 2}), 3),
    Snapshot((4, 2, 3), frozenset({4, 2}), 4),
)


if __name__ == "__main__":
    for number, state in enumerate(PARTITIONS):
        counts = " ".join(f"{z}={state.survivors(ids)}" for z, ids in ZONES.items())
        print(f"P{number} | {state.predict()} | surviving ISR counts {counts}")
    after = replace(PARTITIONS[1], isr=frozenset({3}))
    for setting in ("all", "1", "0"):
        print(f"P1 after A loss | acks={setting} | {after.predict(setting)}")
