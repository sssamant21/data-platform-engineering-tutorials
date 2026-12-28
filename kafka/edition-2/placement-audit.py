"""Chapter 038. Offline placement audit for synthetic, stable assignments."""
import argparse

# Broker ID -> (worker name, worker zone, effective Kafka rack).
BROKERS = {10: ("w1", "A", "A"), 11: ("w2", "A", "A"),
           12: ("w3", "B", "B"), 13: ("w4", "B", "B"),
           14: ("w5", "C", "C"), 15: ("w6", "C", "C")}
# Partition -> (assigned replicas, in-sync replicas).
PARTITIONS = {0: ((10, 12, 14), (10, 12, 14)),
              1: ((10, 11, 14), (10, 11, 14)),
              2: ((11, 13, 15), (11, 13))}
ZONES = ("A", "B", "C")


def inspect(brokers, replicas, isr):
    if any(type(n) is not int or n < 0 for n in (*brokers, *replicas, *isr)):
        raise ValueError("invalid broker ID")
    if len(replicas) != 3 or len(set(replicas)) != 3:
        raise ValueError("expected three distinct replicas")
    if len(set(isr)) != len(isr) or not set(isr) <= set(replicas):
        raise ValueError("invalid ISR")
    workers = {}
    for node, (worker, zone, rack) in brokers.items():
        if not isinstance(worker, str) or not worker.strip() or zone not in ZONES or rack != zone:
            raise ValueError(f"verify placement for broker {node}")
        if workers.setdefault(worker, zone) != zone:
            raise ValueError("conflicting zones for the same worker")
    if not set(replicas) <= brokers.keys():
        raise ValueError("missing broker")
    placement = "".join(brokers[node][1] for node in replicas)
    remaining = [sum(brokers[node][1] != lost for node in isr) for lost in ZONES]
    return placement, remaining


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial", choices=["baseline", "move", "recover", "drift"],
                        default="baseline")
    args = parser.parse_args()
    brokers, partitions = BROKERS.copy(), PARTITIONS.copy()
    if args.trial in ("move", "recover"):
        partitions[1] = ((10, 12, 14), (10, 12, 14))
    if args.trial == "recover":
        partitions[2] = ((11, 13, 15), (11, 13, 15))
    if args.trial == "drift":
        brokers[11] = ("w2", "A", "B")
    for number, (copies, sync) in partitions.items():
        try:
            zones, counts = inspect(brokers, copies, sync)
        except ValueError as error:
            parser.error(str(error))
        risks = [zone for zone, count in zip(ZONES, counts) if count < 2]
        print(f"P{number} | zones={zones} | surviving ISR={counts} | below minimum={risks}")
