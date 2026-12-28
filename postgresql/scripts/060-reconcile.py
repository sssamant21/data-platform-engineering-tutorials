"""Compare a complete synthetic attempt journal with a quiescent primary export."""
import argparse
from contextlib import nullcontext
import csv
import json
from pathlib import Path
import re

TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}")
FIELDS = ["run_id", "request_id", "payload"]
OUTCOMES = {"ack", "rejected", "unknown"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_rows(stream, header, run):
    rows = csv.reader(stream, strict=True)
    require(next(rows, None) == header, "Unexpected CSV header")
    for row in rows:
        require(len(row) == len(header) and all(TOKEN.fullmatch(v) for v in row),
                "Malformed synthetic record")
        require(row[0] == run, "Wrong run")
        yield row[1:]


def reconcile(journal, snapshot, run, attempts, requests, submissions=None):
    require(isinstance(run, str) and TOKEN.fullmatch(run), "Invalid run")
    require(type(attempts) is int and type(requests) is int and attempts >= requests > 0,
            "Invalid independent counts")
    # The lab writes submissions before dispatch, without a header or outcome.
    sent = {}
    if submissions is not None:
        for row in csv.reader(submissions, strict=True):
            require(len(row) == 4 and all(TOKEN.fullmatch(v) for v in row),
                    "Malformed submission")
            source_run, key, value, attempt = row
            require(source_run == run and attempt not in sent, "Wrong run or duplicate submission")
            sent[attempt] = (key, value)
        require(len(sent) == attempts, "Incomplete or excess submissions")
    seen, expected, actual = set(), {}, {}
    for key, value, attempt, outcome in read_rows(journal, FIELDS + ["attempt_id", "outcome"], run):
        require(attempt not in seen and outcome in OUTCOMES, "Duplicate attempt or invalid outcome")
        if submissions is not None:
            require(sent.get(attempt) == (key, value), "Attempt differs from original submission")
        seen.add(attempt)
        original, outcomes = expected.setdefault(key, (value, set()))
        require(original == value, "Request key reused with different payload")
        outcomes.add(outcome)
    require(len(seen) == attempts and len(expected) == requests, "Incomplete or excess journal")
    for key, value in read_rows(snapshot, FIELDS, run):
        require(key in expected and key not in actual, "Unexpected or duplicate primary row")
        require(expected[key][0] == value, "Stored payload mismatch")
        actual[key] = value
    confirmed = resolved = rejected = 0
    for key, (_, outcomes) in expected.items():
        if "ack" in outcomes:
            require(key in actual, "Acknowledged request absent")
            confirmed += 1
        elif "unknown" in outcomes:
            require(key in actual, "Unresolved ambiguous outcome")
            resolved += 1
        else:
            require(key not in actual, "Rejected-only request present")
            rejected += 1
    require(confirmed > 0, "No acknowledged positive control")
    return dict(attempts=attempts, logical_requests=requests, acknowledged=confirmed,
                ambiguous_present=resolved, rejected_only=rejected, stored=len(actual))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--submissions", type=Path,
                        help="Match headerless run_id,request_id,payload,attempt_id records")
    parser.add_argument("--run", required=True)
    parser.add_argument("--attempts", type=int, required=True)
    parser.add_argument("--requests", type=int, required=True)
    args = parser.parse_args()
    try:
        with args.journal.open(encoding="utf-8", newline="") as log, \
             args.snapshot.open(encoding="utf-8", newline="") as db, \
             (args.submissions.open(encoding="utf-8", newline="")
              if args.submissions is not None else nullcontext()) as sent:
            print(json.dumps(reconcile(log, db, args.run, args.attempts, args.requests, sent)))
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
