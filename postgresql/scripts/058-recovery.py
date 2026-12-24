"""Check consecutive recovery samples from the isolated one-slot exercise."""
import argparse
import json
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def assess(rows, run, budget):
    require(type(budget) is int and budget > 0, "Invalid client backend budget")
    require(isinstance(run, str) and run.strip(), "Missing run ID")
    require(isinstance(rows, list) and len(rows) == 3, "Supply three consecutive samples")
    previous = None
    for row in rows:
        require(isinstance(row, dict) and row.get("run") == run, "Wrong run")
        require(row.get("pool") == "ch058_tx" and row.get("user") == "ch058_app",
                "Wrong pool or login")
        for field in ("elapsed_ms", "cl_waiting", "sv_active", "client_backends",
                      "abandoned_transactions", "unexpected_errors"):
            require(type(row.get(field)) is int and row[field] >= 0, "Invalid " + field)
        if previous is not None:
            require(5000 <= row["elapsed_ms"] - previous <= 10000, "Invalid sample interval")
        previous = row["elapsed_ms"]
        require(1 <= row["client_backends"] <= budget, "Outside monitored backend budget")
        require(all(row[k] == 0 for k in ("cl_waiting", "sv_active",
                "abandoned_transactions", "unexpected_errors")), "Residual load or errors")
        for key in ("admin_ok", "direct_ok", "pooled_ok", "lock_free"):
            require(row.get(key) is True, "Missing or unsuccessful " + key)
    return "Three quiet samples within budget. Timeout attribution and live evidence require review."


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("samples", type=Path)
    p.add_argument("--run", required=True)
    p.add_argument("--budget", required=True, type=int)
    args = p.parse_args()
    try:
        print(assess(json.loads(args.samples.read_text(encoding="utf-8"),
                                object_pairs_hook=unique), args.run, args.budget))
    except (ValueError, OSError) as exc:
        p.error(str(exc))
