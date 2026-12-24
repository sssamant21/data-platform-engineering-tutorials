"""Analyze one pgbench 18 lab run (-j 2 -l, no aggregation or retries)."""
import json
import sys
from pathlib import Path


def summarize(directory):
    logs = sorted(Path(directory).glob("txn.*"))
    if (len(logs) != 2 or not logs[0].name[4:].isdigit()
            or logs[1].name != logs[0].name + ".1"):
        raise ValueError("Expected txn.PID and txn.PID.1 for one run")
    widths = set()
    times = []
    failures = skips = 0
    for path in logs:
        if not path.stat().st_size:
            raise ValueError("Empty worker log")
        with path.open(encoding="ascii") as stream:
            for line in stream:
                fields = line.split()
                widths.add(len(fields))
                if len(widths) != 1 or len(fields) not in (6, 7):
                    raise ValueError("Expected uniform raw records")
                if any(not x.isdigit() for x in fields[:2] + fields[3:]):
                    raise ValueError("Invalid numeric field")
                if fields[3] != "0" or int(fields[5]) >= 1000000:
                    raise ValueError("Expected one script and valid fractional seconds")
                value = fields[2]
                if value in ("failed", "deadlock", "serialization"):
                    failures += 1
                elif value == "skipped" and len(fields) == 7:
                    skips += 1
                elif value.isdigit():
                    times.append(int(value))
                else:
                    raise ValueError("Unexpected latency or outcome")
    if not times:
        raise ValueError("No successful transactions")
    times.sort()
    n = len(times)
    result = {"successful": n, "failed": failures, "skipped": skips,
              "attempt_error_pct": 100 * failures / (n + failures),
              "unserved_pct": 100 * (failures + skips) / (n + failures + skips)}
    for p in (50, 95, 99):
        result[f"p{p}_ms"] = times[(p * n + 99) // 100 - 1] / 1000
    return result


if __name__ == "__main__":
    print(json.dumps(summarize(sys.argv[1]), indent=2))
