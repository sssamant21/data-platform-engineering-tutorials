"""Analyze one pgbench 18 lab run (-j 2 -l, no aggregation or retries)."""
import json
import argparse
from pathlib import Path


def summarize(directory, *, rate=False):
    logs = sorted(Path(directory).glob("txn.*"))
    if (len(logs) != 2 or not logs[0].name[4:].isdigit()
            or logs[1].name != logs[0].name + ".1"):
        raise ValueError("Expected txn.PID and txn.PID.1 for one run")
    expected_width = 7 if rate else 6
    lag = []
    times = []
    failures = skips = 0
    workers = {}
    for path in logs:
        if not path.stat().st_size:
            raise ValueError("Empty worker log")
        with path.open(encoding="ascii") as stream:
            for line in stream:
                if not line.endswith("\n"):
                    raise ValueError("Incomplete worker log line")
                fields = line.split()
                if len(fields) != expected_width:
                    raise ValueError("Check rate mode, log width and disabled retries")
                if any(not x.isdigit() for x in fields[:2] + fields[3:]):
                    raise ValueError("Invalid numeric field")
                if fields[3] != "0" or int(fields[5]) >= 1000000:
                    raise ValueError("Expected one script and valid fractional seconds")
                # A client belongs to one worker throughout a pgbench run.
                if workers.setdefault(int(fields[0]), path) != path:
                    raise ValueError("Client appears in multiple worker logs")
                value = fields[2]
                if value in ("failed", "deadlock", "serialization"):
                    failures += 1
                elif value == "skipped" and len(fields) == 7:
                    skips += 1
                elif value.isdigit():
                    times.append(int(value))
                    if rate:
                        lag.append(int(fields[6]))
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
    if rate:
        lag.sort()
        result['successful_schedule_lag_p95_ms'] = lag[(95 * n + 99) // 100 - 1] / 1000
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--rate-log", action="store_true", help="pgbench used --rate and no retries")
    args = parser.parse_args()
    print(json.dumps(summarize(args.directory, rate=args.rate_log), indent=2))
