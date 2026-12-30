"""Offline exercise for Chapter 103. Screens two specific designs only."""
from dataclasses import dataclass, replace

# Event Hubs Standard limits used in the lesson. Recheck before reuse.
MAX_PARTITIONS = 32
MAX_HOURS = 7 * 24


@dataclass(frozen=True)
class Requirements:
    partitions: int = 12
    hours: int | None = 60
    broker_control: bool = False
    staffed: bool = False
    # Evidence from a hypothetical Event Hubs client compatibility test.
    client_test: str = "pending"
    existing_partitions: int | None = None  # None means a new Standard event hub


def review(r):
    if (any(type(v) is not int or v < 1 for v in (r.partitions, r.hours))
            or type(r.broker_control) is not bool or type(r.staffed) is not bool
            or r.client_test not in ("pending", "pass", "fail")):
        return "UNKNOWN", "UNKNOWN"
    aks = "EVALUATE" if r.staffed else "HOLD staffing"
    if r.broker_control:
        hubs = "EXCLUDE control"
    elif r.partitions > MAX_PARTITIONS or r.hours > MAX_HOURS:
        hubs = "EXCLUDE limits"
    elif r.existing_partitions is not None and (
            type(r.existing_partitions) is not int or not 1 <= r.existing_partitions <= MAX_PARTITIONS):
        hubs = "UNKNOWN"
    elif r.existing_partitions is not None and r.existing_partitions != r.partitions:
        hubs = "HOLD fixed partitions"
    elif r.client_test == "fail":
        hubs = "HOLD compatibility"
    elif r.client_test == "pending":
        hubs = "TEST clients"
    else:
        hubs = "EVALUATE"
    return aks, hubs


if __name__ == "__main__":
    orders = Requirements()
    tested = replace(orders, client_test="pass")
    staffed = replace(tested, staffed=True)
    cases = [
        (orders, "HOLD staffing", "TEST clients"),
        (tested, "HOLD staffing", "EVALUATE"),
        (staffed, "EVALUATE", "EVALUATE"),
        (replace(staffed, broker_control=True), "EVALUATE", "EXCLUDE control"),
        (replace(tested, broker_control=True), "HOLD staffing", "EXCLUDE control"),
        (replace(staffed, client_test="fail"), "EVALUATE", "HOLD compatibility"),
        (replace(staffed, partitions=32, hours=168), "EVALUATE", "EVALUATE"),
        (replace(staffed, partitions=33), "EVALUATE", "EXCLUDE limits"),
        (replace(staffed, hours=169), "EVALUATE", "EXCLUDE limits"),
        (replace(orders, hours=None), "UNKNOWN", "UNKNOWN"),
    ]
    for label, (r, aks, hubs) in zip("ABCDEFGHIJ", cases, strict=True):
        result = review(r)
        if result != (aks, hubs):
            raise AssertionError((label, result))
        print(f"{label} | {aks} | {hubs}")
    bad = [dict(partitions=0), dict(hours=-1), dict(partitions=True),
           dict(staffed="yes"), dict(broker_control=None), dict(client_test="maybe")]
    for fields in bad:
        if review(replace(orders, **fields)) != ("UNKNOWN", "UNKNOWN"):
            raise AssertionError(fields)
    print("PASS 10 scenarios and 6 invalid inputs")
