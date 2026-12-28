"""Read-only rehearsal for broker 10 returning before broker 11 maintenance."""
import csv
from pathlib import Path

ALL = {10, 11, 12}
FIELDS = "minute active p0_isr p1_isr offline quorum_ok telemetry_ok ack_p99_ms probe_ok".split()


def ids(raw):
    values = [int(v) for v in raw.split()]
    if len(values) != len(set(values)) or not set(values) <= ALL:
        raise ValueError("Unexpected or duplicate broker")
    return set(values)


def check(row):
    if set(row) != set(FIELDS) or None in row.values():
        raise ValueError("Invalid columns")
    for field in ("quorum_ok", "telemetry_ok", "probe_ok"):
        if row[field] not in ("0", "1"):
            raise ValueError("Invalid flag")
    offline, latency = int(row["offline"]), int(row["ack_p99_ms"])
    if min(offline, latency) < 0:
        raise ValueError("Invalid measurement")
    active = ids(row["active"])
    replicas = [ids(row[k]) for k in ("p0_isr", "p1_isr")]
    if offline or row["quorum_ok"] == "0" or not {11, 12} <= active:
        return "ESCALATE"
    if any(not {11, 12} <= group for group in replicas):
        return "ESCALATE"
    if row["telemetry_ok"] == "0" or any(not group <= active for group in replicas):
        return "UNKNOWN"
    if row["probe_ok"] == "0" or latency > 50:
        return "CLIENT HOLD"
    if active != ALL or any(group != ALL for group in replicas):
        return "CATCH UP"
    return "HEALTHY"


def replay(rows):
    if not rows:
        raise ValueError("Empty timeline")
    first = None
    escalated = False
    result = []
    for minute, row in enumerate(rows):
        if int(row["minute"]) != minute:
            raise ValueError("Missing or out-of-order minute")
        state = check(row)
        escalated |= state == "ESCALATE"
        if escalated:
            state = "ESCALATE"
        if state == "HEALTHY":
            if first is None:
                first = minute
            state = "REVIEW" if minute - first >= 2 else "WATCH"
        else:
            first = None
        result.append(state)
    return result


if __name__ == "__main__":
    with Path(__file__).with_name("broker-recovery.csv").open(
            encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected header")
        for minute, state in enumerate(replay(list(reader))):
            print(f"+{minute} min | {state}")
