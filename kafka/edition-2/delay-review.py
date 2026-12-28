"""Offline deadline replay. No Kafka, Prometheus or paging connections."""
import csv
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
assess = run_path(str(HERE / "budget-burn.py"))["assess"]
FIELDS = ["slot", "late", "repaired", "up", "reconcile_age_s"]


def replay(rows):
    if len(rows) != 34:
        raise ValueError("Expected 34 consecutive slots")
    history = [0] * 720
    outstanding = 0
    stable = None
    result = []
    for i, row in enumerate(rows, 1):
        if set(row) != set(FIELDS) or None in row.values():
            raise ValueError("Malformed row")
        slot, late, fixed, up, age = (int(row[k]) for k in FIELDS)
        if slot != i or not 0 <= late <= 500 or not 0 <= fixed <= outstanding:
            raise ValueError("Invalid slot or event counts")
        if up not in (0, 1):
            raise ValueError("Invalid scrape flag")
        outstanding += late - fixed
        history.append(late)
        windows = [(500 * n, sum(history[-n:])) for n in (10, 60, 120, 720)]
        burns, decision = assess(windows)
        if not up or not 0 <= age <= 90:
            state = "UNKNOWN"
        elif decision == "PAGE":
            state = "FIRING"
        elif outstanding or late:
            state = "OPEN"
        else:
            state = "WATCH"
        if state == "WATCH":
            if stable is None:
                stable = i
            if i - stable >= 10:
                state = "REVIEW"
        else:
            stable = None
        elapsed = 30 * i
        result.append((f"09:{elapsed//60:02}:{elapsed%60:02}", state, outstanding, burns))
    return result


if __name__ == "__main__":
    with (HERE / "delay-slots.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected header")
        timeline = replay(list(reader))
    print("UTC state outstanding burn(5m/30m/1h/6h)")
    previous = None
    for time, state, pending, rates in timeline:
        if state != previous:
            print(time, state, pending, "/".join(f"{float(x):.2f}" for x in rates))
        previous = state
