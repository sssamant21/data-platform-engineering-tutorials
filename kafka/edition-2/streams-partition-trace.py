"""Offline partition trace using an explicit teaching lookup, not Kafka's partitioner."""
import argparse
from collections import Counter

ROUTE = {"Ada": 1, "Bo": 0, "Cy": 1}
# input partition, offset, order key, customer value
ORDERS = (
    (0, 10, "o1", "Ada"),
    (0, 11, "o2", "Bo"),
    (1, 20, "o3", "Ada"),
    (1, 21, "o4", "Cy"),
    (0, 12, "o5", "Ada"),
)


def trace(records, shuffle=True):
    if type(shuffle) is not bool:
        raise ValueError("Choose a routing mode")
    last = {}
    counts = [Counter(), Counter()]
    steps = []
    for partition, offset, order, customer in records:
        if type(partition) is not int or partition not in (0, 1):
            raise ValueError("Unknown input partition")
        if type(offset) is not int or offset <= last.get(partition, -1):
            raise ValueError("Offsets must increase within each input partition")
        if not isinstance(order, str) or not order.strip() or customer not in ROUTE:
            raise ValueError("Expected an order key and a known customer")
        last[partition] = offset
        destination = ROUTE[customer] if shuffle else partition
        counts[destination][customer] += 1
        steps.append((partition, offset, order, customer, destination, counts[destination][customer]))
    return steps, [dict(sorted(c.items())) for c in counts]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["routed", "local", "duplicate"], default="routed")
    case = parser.parse_args().case
    records = ORDERS + ((1, 22, "o1", "Ada"),) if case == "duplicate" else ORDERS
    steps, stores = trace(records, case != "local")
    for p, offset, key, customer, dest, total in steps:
        print(f"p{p}@{offset} {key} -> {customer} | task {dest} count={total}")
    for index, store in enumerate(stores):
        print(f"store {index}: {store}")
