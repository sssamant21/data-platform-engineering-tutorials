"""Score synthetic burst trials. Copy durations are projections."""
import csv
from fractions import Fraction as F
from pathlib import Path

PHASES = ("healthy", "degraded", "moderate", "fast")
FIELDS = ("phase trial events ack_ms delivery_ms drain_s min_isr_seen "
          "offline missing duplicates copy_mib_s").split()


def score(row):
    if set(row) != set(FIELDS) or None in row.values() or row["phase"] not in PHASES:
        raise ValueError("Invalid trial")
    v = {k: int(row[k]) for k in FIELDS[1:-1]}
    if v["trial"] not in (1, 2, 3) or min(v.values()) < 0 or v["min_isr_seen"] > 3:
        raise ValueError("Invalid trial number or measurement")
    issues = []
    for name, limit in (("ack_ms", 50), ("delivery_ms", 200), ("drain_s", 120),
                        ("offline", 0), ("missing", 0), ("duplicates", 0)):
        if v[name] > limit:
            issues.append(name)
    if v["events"] != 1800000:
        issues.append("schedule")
    if v["min_isr_seen"] < (3 if row["phase"] == "healthy" else 2):
        issues.append("ISR")
    hours = None
    if row["phase"] in ("moderate", "fast"):
        gross = int(row["copy_mib_s"])
        if gross < 0:
            raise ValueError("Negative copy rate")
        if gross <= 8:
            issues.append("no catch-up")
        else:
            hours = F("4300.8") * 1024 / (gross - 8) / 3600
            if hours > 4:
                issues.append("copy")
    elif row["copy_mib_s"] != "":
        raise ValueError("Unexpected copy measurement")
    return (row["phase"], v["trial"]), (issues, hours)


def review(rows):
    trials = {}
    for row in rows:
        key, result = score(row)
        if key in trials:
            raise ValueError("Duplicate trial")
        trials[key] = result
    if len(trials) != 12:
        raise ValueError("Incomplete evidence")
    for phase in PHASES:
        failed = []
        for i in (1, 2, 3):
            issues, hours = trials[phase, i]
            if issues:
                detail = ", ".join(issues)
                if hours is not None:
                    detail += f" ({float(hours):.2f} h projected)"
                failed.append(f"T{i} {detail}")
        print(phase, "HOLD | " + " | ".join(failed) if failed else "sample checks met")


if __name__ == "__main__":
    with Path(__file__).with_name("capacity-trials.csv").open(
            encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected header")
        review(reader)
