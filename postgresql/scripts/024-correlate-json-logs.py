#!/usr/bin/env python3
"""Bounded, text-free correlation of Chapter 024 PG18 JSON logs and client records."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re

SOURCE = "chapter004-primary-55432"
MAX_BYTES = 16 * 1024 * 1024
MAX_LINE = 1024 * 1024
MAX_ROWS = 100000
DURATION = re.compile(r"^duration:\s+([0-9]+(?:\.[0-9]+)?)\s+ms\b")
SESSION = re.compile(r"[0-9a-f]{1,16}\.[0-9a-f]{1,8}")
STATE = re.compile(r"[0-9A-Z]{5}")


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?: UTC|Z|[+-]\d{2}:\d{2})", value):
        raise ValueError("invalid or timezone-free timestamp")
    if value.endswith(" UTC"):
        value = value[:-4] + "+00:00"
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError("nonstandard JSON number")


def read_jsonl(path):
    rows = []
    total = 0
    with Path(path).open("rb") as handle:
        while True:
            line = handle.readline(MAX_LINE + 1)
            if not line:
                break
            total += len(line)
            if len(line) > MAX_LINE or total > MAX_BYTES or len(rows) >= MAX_ROWS:
                raise ValueError("input exceeds lab evidence limit")
            if not line.endswith(b"\n") or not line.strip():
                raise ValueError("partial or blank JSON record")
            row = json.loads(line.decode("utf-8"), object_pairs_hook=unique_object,
                             parse_constant=reject_constant)
            if not isinstance(row, dict):
                raise ValueError("object required")
            rows.append(row)
    return rows


def sqlstate(value):
    if value is not None and (not isinstance(value, str) or not STATE.fullmatch(value)):
        raise ValueError("invalid SQLSTATE")
    return value


def identifier(value, width):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{%d}" % width, value)) and int(value, 16) != 0


def identity(pid, session):
    return (type(pid) is int and 0 < pid < 2**31 and isinstance(session, str)
            and bool(SESSION.fullmatch(session)) and int(session.split(".")[1], 16) == pid)


def correlate(logs, traces, source_id, skew_ms=500):
    if source_id != SOURCE or type(skew_ms) is not int or not 0 <= skew_ms <= 5000:
        raise ValueError("fixed source and bounded skew required")
    if len(traces) != 3:
        raise ValueError("expected exactly three workload records")
    apps, results, spans, operations, epochs = {}, [], set(), set(), set()
    for trace in traces:
        trace_id, span = trace["trace_id"], trace["span_id"]
        if not identifier(trace_id, 32) or not identifier(span, 16) or span in spans:
            raise ValueError("invalid or duplicate trace/span identifier")
        if trace["source_id"] != source_id or trace["database"] != "ops_lab":
            raise ValueError("trace outside source/database contract")
        app = trace["application_name"]
        if app != "c024_" + trace_id or app in apps:
            raise ValueError("invalid/duplicate application tag")
        op = trace["operation"]
        if op not in ("fast", "slow", "timeout") or op in operations:
            raise ValueError("invalid or repeated operation")
        epoch = trace["postmaster_start_epoch"]
        if not isinstance(epoch, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,6})?", epoch):
            raise ValueError("invalid postmaster epoch")
        start, end = timestamp(trace["start"]), timestamp(trace["end"])
        if end < start or end - start > timedelta(seconds=30):
            raise ValueError("invalid trace interval")
        duration = trace["duration_ms"]
        if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 <= duration <= 30000:
            raise ValueError("invalid client duration")
        pid, session = trace["pid"], trace["session_id"]
        if not ((pid is None and session is None) or identity(pid, session)):
            raise ValueError("invalid trace session identity")
        outcome, exit_code = trace["outcome"], trace["client_exit_code"]
        state = sqlstate(trace["state_code"])
        if outcome == "success":
            if type(exit_code) is not int or exit_code != 0 or state is not None or pid is None:
                raise ValueError("inconsistent success")
        elif outcome == "error":
            if type(exit_code) is not int or exit_code == 0:
                raise ValueError("inconsistent error")
        elif outcome == "client_timeout":
            if any(v is not None for v in (exit_code, state, pid, session)):
                raise ValueError("inconsistent client deadline record")
        else:
            raise ValueError("invalid client outcome")
        confirmed = trace["statement_timeout_confirmed"]
        if type(confirmed) is not bool or (confirmed and (op != "timeout" or outcome != "error"
                or exit_code != 1 or state != "57014" or pid is None)):
            raise ValueError("inconsistent timeout classification")
        row = dict(trace_id=trace_id, span_id=span, operation=op, application_name=app,
                   pid=pid, session_id=session, postmaster_start_epoch=epoch,
                   start=start.isoformat(), end=end.isoformat(), duration_ms=duration,
                   outcome=outcome, client_exit_code=exit_code, state_code=state,
                   statement_timeout_confirmed=confirmed,
                   server_events=[], match_status="NO_MATCH_NOT_PROOF_OF_HEALTH")
        apps[app] = (row, start, end)
        spans.add(span)
        operations.add(op)
        epochs.add(epoch)
        results.append(row)
    if len(epochs) != 1:
        raise ValueError("mixed primary epochs")
    seen, duplicate_count = {}, 0
    tolerance = timedelta(milliseconds=skew_ms)
    for log in logs:
        app = log.get("application_name")
        if log.get("dbname") != "ops_lab" or not isinstance(app, str) or app not in apps:
            continue
        row, start, end = apps[app]
        if not identity(log.get("pid"), log.get("session_id")):
            raise ValueError("malformed server session identity for tagged event")
        if log["pid"] != row["pid"] or log["session_id"] != row["session_id"]:
            continue
        moment = timestamp(log.get("timestamp"))
        line = log.get("line_num")
        if type(line) is not int or not 0 < line < 2**63:
            raise ValueError("invalid server line number")
        key = (log["session_id"], log["pid"], line)
        if key in seen:
            if log != seen[key]:
                raise ValueError("conflicting duplicate server identity")
            duplicate_count += 1
            continue
        seen[key] = log
        state = sqlstate(log.get("state_code"))
        query_id = log.get("query_id")
        if query_id is not None and (type(query_id) is not int or not -(2**63) <= query_id < 2**63):
            raise ValueError("invalid query identifier")
        if not start - tolerance <= moment <= end + tolerance:
            continue
        severity = log.get("error_severity")
        message = log.get("message", "")
        duration = DURATION.match(message) if isinstance(message, str) else None
        if severity in ("ERROR", "FATAL", "PANIC"):
            duration_ms, kind = None, "server_error"
        elif duration is not None and severity == "LOG":
            duration_ms = float(duration[1])
            if not math.isfinite(duration_ms):
                raise ValueError("nonfinite server duration")
            kind = "completed_duration"
        else:
            continue
        event = dict(timestamp=moment.isoformat(), session_line=line, kind=kind,
                     state_code=state, duration_ms=duration_ms,
                     query_id=str(query_id) if query_id is not None else None)
        row["server_events"].append(event)
        row["match_status"] = "MATCHED_SESSION_EVENTS_NOT_ONE_TO_ONE_SPANS"
    for row in results:
        row["server_events"].sort(key=lambda event: event["session_line"])
    return dict(valid=True, source_id=source_id, skew_tolerance_ms=skew_ms,
                duplicate_records_skipped=duplicate_count, traces=results,
                limitation="Session-window associations only; raw logs remain sensitive.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("logs")
    cli.add_argument("traces")
    cli.add_argument("--source-id", required=True)
    cli.add_argument("--skew-ms", type=int, default=500)
    args = cli.parse_args()
    try:
        result = correlate(read_jsonl(args.logs), read_jsonl(args.traces),
                           args.source_id, args.skew_ms)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError):
        # Never echo filenames, raw JSON, exception keys or arbitrary diagnostics.
        print(json.dumps({"valid": False, "reason": "Invalid or unreadable correlation evidence"}))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
