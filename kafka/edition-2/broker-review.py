"""Compare synthetic one-minute windows. No JMX or cluster connection."""
import csv
import math
from pathlib import Path

RATES = {"steady": 10000, "overlap": 30000, "isolated": 30000}
FIELDS = ("run broker events_s ack_p99_ms queue_p99_ms local_p99_ms "
          "remote_p99_ms handler_idle network_idle cpu_pct gc_max_ms "
          "tx_mib_s w_await_ms aqu_sz").split()


def validate(rows):
    data = {}
    for row in rows:
        if set(row) != set(FIELDS) or None in row.values():
            raise ValueError("Malformed row")
        run, broker = row["run"], row["broker"]
        if run not in RATES or broker not in ("10", "11", "12") or (run, broker) in data:
            raise ValueError("Unknown or duplicate window")
        values = {key: float(row[key]) for key in FIELDS[2:]}
        if any(not math.isfinite(x) or x < 0 for x in values.values()):
            raise ValueError("Invalid measurement")
        if max(values["handler_idle"], values["network_idle"]) > 1 or values["cpu_pct"] > 100:
            raise ValueError("Check percentage units")
        if values["events_s"] != RATES[run]:
            raise ValueError("Unexpected offered rate")
        data[run, broker] = values
    if len(data) != 9:
        raise ValueError("Missing window")
    for run in RATES:
        if len({data[run, b]["ack_p99_ms"] for b in ("10", "11", "12")}) != 1:
            raise ValueError("Conflicting producer observations")
    return data


def report(data):
    for run in RATES:
        rows = {b: data[run, b] for b in ("10", "11", "12")}
        ack = rows["10"]["ack_p99_ms"]
        slow = max(rows, key=lambda b: rows[b]["queue_p99_ms"])
        status = "PASS" if ack <= 50 else "HOLD"
        print(f"{run}: ack p99 {ack:g} ms {status} | highest queue p99: "
              f"broker {slow} ({rows[slow]['queue_p99_ms']:g} ms, ties use lowest ID)")
    for field in ("ack_p99_ms", "queue_p99_ms", "local_p99_ms", "w_await_ms"):
        old = data["overlap", "10"][field]
        new = data["isolated", "10"][field]
        change = f"{(new-old)/old:+.1%}" if old else "undefined"
        print(f"{field}: {old:g} -> {new:g} ms ({change})")


if __name__ == "__main__":
    with Path(__file__).with_name("broker-windows.csv").open(
            encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected header")
        report(validate(reader))
