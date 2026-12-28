"""Check the proposed project brief and derive test inputs. No live traffic."""
import json
from pathlib import Path

BRIEF = Path(__file__).with_name("order-brief.json")


def calculate(p):
    fixed = {"project": "order-platform", "status": "proposed",
             "topic": "orders.accepted", "key": "order_id", "identity": "event_id",
             "classification": "synthetic-internal", "acks": "all"}
    for field, value in fixed.items():
        if p.get(field) != value:
            raise ValueError(field)
    owners = p.get("owners")
    if not isinstance(owners, dict):
        raise ValueError("owners")
    for role in ("acceptance", "delivery", "freshness", "access", "recovery", "release"):
        if not isinstance(owners.get(role), str) or not owners[role].strip():
            raise ValueError(role)
    for field in ("partitions", "replication_factor", "min_isr", "baseline_eps",
                  "peak_eps", "peak_seconds", "record_bytes", "replay_hours",
                  "retention_hours", "replay_deadline_seconds", "peak_p95_ms",
                  "max_freshness_seconds", "rpo_seconds", "rto_seconds"):
        if type(p.get(field)) is not int or p[field] <= 0:
            raise ValueError(field)
    if (p["partitions"], p["replication_factor"], p["min_isr"]) != (12, 3, 2):
        raise ValueError("project layout")
    window = p["replay_hours"] * 3600
    reserve = p["retention_hours"] * 3600 - window
    deadline = p["replay_deadline_seconds"]
    if reserve < deadline:
        raise ValueError("project replay margin")
    if p["peak_eps"] < p["baseline_eps"] or p["peak_seconds"] > window:
        raise ValueError("load profile")
    # The peak replaces the baseline for one interval inside the replay window.
    peak = p["peak_eps"] * p["peak_seconds"]
    events = (window - p["peak_seconds"]) * p["baseline_eps"] + peak
    return peak, events, events * p["record_bytes"], (events + deadline - 1) // deadline


if __name__ == "__main__":
    plan = json.loads(BRIEF.read_text(encoding="utf-8"))
    peak, events, size, rate = calculate(plan)
    print(f"Peak events: {peak:,}")
    print(f"Replay events: {events:,}")
    print(f"Replay payload: {size / 2**30:.3f} GiB")
    print(f"Minimum whole replay rate: {rate:,} events/s")
    print(f"Concurrent replay and peak live reads: {rate + plan['peak_eps']:,} events/s")
