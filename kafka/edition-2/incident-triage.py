"""Read the fixed Chapter 067 UTC exercise. No Kafka access or paging."""
import argparse
import csv
from datetime import datetime
from pathlib import Path

FIELDS = "utc checked late p0_commit p0_end p1_commit p1_end offline urp source note".split()


def minute(value):
    t = datetime.strptime(value, "%H:%M")
    if t.strftime("%H:%M") != value:
        raise ValueError("Use HH:MM UTC")
    return t.hour * 60 + t.minute


def timeline(rows, cutoff):
    stop = minute(cutoff)
    previous = -1
    result = []
    for row in rows:
        if set(row) != set(FIELDS) or any(v is None for v in row.values()):
            raise ValueError("Unexpected CSV structure")
        now = minute(row["utc"])
        if now <= previous:
            raise ValueError("Expected increasing times on one UTC day")
        previous = now
        if now > stop:
            continue
        source = row["source"]
        if source not in {"monitor", "release", "commander", "application"} or not row["note"].strip():
            raise ValueError("Missing evidence or unknown source")
        values = [row[k] for k in FIELDS[1:9]]
        detail = ""
        if source == "monitor":
            n, late, c0, e0, c1, e1, offline, urp = map(int, values)
            if n != 100 or not 0 <= late <= n or not 0 <= c0 <= e0 or not 0 <= c1 <= e1 or min(offline, urp) < 0:
                raise ValueError("Check sample size, offsets and counts")
            detail = f" late={late}/{n} gaps={e0-c0},{e1-c1} offline={offline} urp={urp}"
        elif any(values):
            raise ValueError("Unexpected metrics on an incident note")
        result.append(f"{row['utc']} {source}{detail} | {row['note']}")
    if not result:
        raise ValueError("No evidence at this cutoff")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", default="10:08", help="HH:MM UTC")
    with Path(__file__).with_name("incident-timeline.csv").open(encoding="utf-8", newline="") as f:
        print(*timeline(csv.DictReader(f), parser.parse_args().as_of), sep="\n")
