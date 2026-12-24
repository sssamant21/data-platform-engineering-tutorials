#!/usr/bin/env python3
"""Summarize one EXPLAIN JSON plan; does not execute SQL or diagnose automatically."""
import argparse
import json
import math
import os
import stat

NODE_TYPES = {
    "Result", "ProjectSet", "ModifyTable", "Append", "Merge Append", "Recursive Union",
    "BitmapAnd", "BitmapOr", "Seq Scan", "Sample Scan", "Gather", "Gather Merge",
    "Index Scan", "Index Only Scan", "Bitmap Heap Scan", "Bitmap Index Scan",
    "Tid Scan", "Tid Range Scan", "Subquery Scan", "Function Scan", "Table Function Scan",
    "Values Scan", "CTE Scan", "Named Tuplestore Scan", "WorkTable Scan", "Foreign Scan",
    "Custom Scan", "Nested Loop", "Merge Join", "Hash Join", "Materialize", "Memoize",
    "Sort", "Incremental Sort", "Group", "Aggregate", "WindowAgg", "Unique",
    "SetOp", "LockRows", "Limit", "Hash"
}
BUFFER_FIELDS = ("Shared Hit Blocks", "Shared Read Blocks", "Shared Dirtied Blocks",
                 "Shared Written Blocks", "Local Hit Blocks", "Local Read Blocks",
                 "Local Dirtied Blocks", "Local Written Blocks", "Temp Read Blocks", "Temp Written Blocks")
WAL_FIELDS = ("WAL Records", "WAL FPI", "WAL Bytes", "WAL Buffers Full")
MAX_BYTES = 10_000_000


def number(value, field):
    if type(value) not in (int, float) or value < 0 or value > 1e100 or not math.isfinite(value):
        raise ValueError("invalid numeric field: " + field)
    return value


def optional(node, field):
    return number(node[field], field) if field in node else None


def count(value, field):
    if type(value) is not int:
        raise ValueError("invalid count: " + field)
    return number(value, field)


def counts(node, fields):
    return {k: count(node[k], k) for k in fields if k in node}


def summarize(document):
    if not isinstance(document, list) or len(document) != 1 or not isinstance(document[0], dict):
        raise ValueError("one EXPLAIN JSON document required")
    top = document[0]
    if not isinstance(top.get("Plan"), dict):
        raise ValueError("root Plan required")
    nodes, stack = [], [(top["Plan"], "0", 0)]
    while stack:
        node, path, depth = stack.pop()
        if not isinstance(node, dict) or depth > 64 or len(nodes) >= 1000:
            raise ValueError("invalid/excessive plan structure")
        node_type = node.get("Node Type")
        if not isinstance(node_type, str):
            raise ValueError("Node Type required")
        estimated = optional(node, "Plan Rows")
        actual = optional(node, "Actual Rows")
        loops = count(node["Actual Loops"], "Actual Loops") if "Actual Loops" in node else None
        if (actual is None) != (loops is None):
            raise ValueError("actual rows and loops must appear together")
        ratio, row_product = None, None
        if actual is None:
            comparison = "not_measured"
        elif loops == 0:
            if actual != 0:
                raise ValueError("unexecuted node has nonzero actual rows")
            comparison, row_product = "not_executed", 0
        else:
            row_product = actual * loops
            if not math.isfinite(row_product):
                raise ValueError("nonfinite row product")
            if estimated is None:
                comparison = "estimate_missing"
            elif estimated == 0:
                comparison = "both_zero" if actual == 0 else "positive_output_with_zero_estimate"
            else:
                comparison, ratio = "measured_ratio_not_a_diagnosis", actual / estimated
                if not math.isfinite(ratio):
                    raise ValueError("nonfinite row ratio")
        nodes.append({
            "path": path, "depth": depth,
            "node_type": node_type if node_type in NODE_TYPES else "Other",
            "estimated_rows_per_invocation": estimated,
            "actual_rows_per_loop": actual, "actual_loops": loops,
            "approx_rows_across_loops": row_product,
            "actual_to_estimated_rows": ratio, "comparison": comparison,
            "startup_cost_units": optional(node, "Startup Cost"),
            "total_cost_units": optional(node, "Total Cost"),
            "actual_startup_time_ms_per_loop": optional(node, "Actual Startup Time"),
            "actual_total_time_ms_per_loop": optional(node, "Actual Total Time"),
            "buffers_as_reported_inclusive": counts(node, BUFFER_FIELDS),
            "wal_as_reported_inclusive": counts(node, WAL_FIELDS)
        })
        children = node.get("Plans", [])
        if not isinstance(children, list) or len(children) + len(stack) + len(nodes) > 1000:
            raise ValueError("Plans must be a list")
        for index in range(len(children) - 1, -1, -1):
            stack.append((children[index], path + "." + str(index), depth + 1))
    if not isinstance(top.get("Planning", {}), dict):
        raise ValueError("invalid Planning object")
    return {
        "schema_version": 2,
        "planning_buffers": counts(top.get("Planning", {}), BUFFER_FIELDS),
        "planning_time_ms": optional(top, "Planning Time"),
        "execution_time_ms": optional(top, "Execution Time"),
        "nodes": nodes,
        "limitations": [
            "Rows can be averaged/rounded and producers can stop early; products are approximate.",
            "Parent buffers/times can include child work: do not add inclusive observations.",
            "No conditions, outputs, relation names or query text exported; raw plans remain restricted.",
            "A plan summary does not establish statement safety, client latency or a tuning decision."
        ]
    }


def reject_constant(value):
    raise ValueError("nonfinite JSON value")


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("plan input exceeds limit")
    return summarize(json.loads(raw, parse_constant=reject_constant,
                                object_pairs_hook=unique_pairs))


def read_plan(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("regular plan file required")
        return f.read(MAX_BYTES + 1)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan")
    args = cli.parse_args()
    try:
        result = parse(read_plan(args.plan))
    except (ValueError, OSError, OverflowError, RecursionError):
        print(json.dumps({"valid": False, "reason": "Invalid or unreadable plan input"}))
        raise SystemExit(2)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
