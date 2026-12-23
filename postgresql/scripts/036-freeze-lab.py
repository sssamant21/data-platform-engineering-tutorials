"""Autovacuum threshold and freeze evidence exercise on the Chapter 004 primary."""
import json
import math
import os
from pathlib import Path
import runpy
import secrets
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs" / "sql"
STAGES = ("baseline","tuned","churn","vacuumed","restored")
ORDER = ("settings",*STAGES,"cleanup")
BASE = {"fillfactor=80","autovacuum_vacuum_scale_factor=0.1"}
TUNED = {"fillfactor=80"} | {"autovacuum_vacuum_scale_factor=0.02","autovacuum_vacuum_threshold=100"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def threshold(estimate, cap, base=100, scale=0.02):
    check(type(estimate) in (int,float) and math.isfinite(estimate) and estimate >= 0
          and type(cap) is int and cap >= -1, "Unknown threshold inputs")
    check(type(base) is int and base>=0 and math.isfinite(scale) and scale>=0, "Bad override")
    raw = base + scale * estimate
    return raw if cap == -1 else min(raw,cap)


def verify(raw, tag):
    lines = raw.splitlines()
    check(lines[:1] == ["1"] and tuple(lines[1::2]) == ORDER
          and len(lines) == 1+2*len(ORDER) and lines[-1]=="t", "Evidence or cleanup missing")
    result = {key:json.loads(value) for key,value in zip(ORDER[:-1],lines[2::2])}
    settings = result["settings"]
    check(settings["track_counts"]=="on" and settings["autovacuum"] in ("on","off"),
          "Missing statistics configuration")
    previous = result["baseline"]
    for stage in STAGES:
        row = result[stage]
        check(row["tag"] == tag and row["guard"] is True
              and all(row[k] == previous[k] for k in ("pid","start","db","table_oid")),
              "Source or object drift")
        check(math.isfinite(row["at"]) and row["at"]>=previous["at"], "Clock regression")
        check(set(row["options"]) == (BASE if stage in ("baseline","restored") else TUNED),
              "Incorrect table options")
        expected = [100000,25000,0,5000] if stage in ("baseline","tuned") else [95000,20000,15000,0]
        check(row["truth"] == expected, "Fixture mismatch")
        for key in ("heap","indexes","live","dead","updates","hot","deletes","manual_count","auto_count",
                    "workers","prepared","slot_xmin","slot_catalog_xmin","feedback"):
            check(type(row[key]) is int and row[key]>=0, "Invalid size or counter")
        check(min(row["heap"],row["indexes"])>0 and row["hot"]<=row["updates"], "Invalid sample")
        for key in ("db_xid","table_xid","db_mxid","table_mxid"):
            check(type(row[key]) is int, "Missing age")
        previous = row
    cap = int(settings["autovacuum_vacuum_max_threshold"])
    base = int(settings["autovacuum_vacuum_threshold"])
    scale = float(settings["autovacuum_vacuum_scale_factor"])
    estimate = result["baseline"]["estimate"]
    result["thresholds_at_baseline_estimate"] = {
        "server_without_overrides":threshold(estimate,cap,base,scale),
        "original_table":threshold(estimate,cap,base,0.1),
        "tuned_table":threshold(estimate,cap)}
    result["worker_ceiling"] = min(int(settings["autovacuum_max_workers"]),
                                   int(settings["autovacuum_worker_slots"]))
    result["reset_changed"] = any(result[s]["reset"] != result["baseline"]["reset"] for s in STAGES)
    result["autovacuum_evidence_changed"] = any(
        result[s][k] != result["baseline"][k] for s in STAGES for k in ("auto_count","autovacuum"))
    return result


def main():
    root = Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    tag = "ch036-"+secrets.token_hex(12)
    directory = Path(tempfile.mkdtemp(prefix="evidence-036-",dir=root))
    print("Private evidence", directory, tag, flush=True)
    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root,"lab_admin")
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
            + " AND current_setting('track_counts')='on' AND to_regnamespace('ch036') IS NULL THEN 1 ELSE 0 END;")
    args = H["args_for"](root,"lab_admin")+["-v","tag="+tag,"-c",gate]
    for phase in ("setup","investigate","cleanup"):
        args += ["-f",str(SQL / ("036-"+phase+".sql"))]
    env = H["env_for"](root/"credentials.pgpass")
    env["PGAPPNAME"] = tag
    env["PGOPTIONS"] += (" -c statement_timeout=45s -c lock_timeout=2s -c transaction_timeout=90s"
                         " -c DateStyle=ISO -c client_min_messages=warning")
    try:
        p = subprocess.run(args,env=env,capture_output=True,timeout=240)
    except subprocess.TimeoutExpired as exc:
        H["private_write"](directory/"timeout.stdout",exc.stdout or b"")
        H["private_write"](directory/"timeout.stderr",exc.stderr or b"")
        raise
    H["private_write"](directory/"run.stdout",p.stdout)
    H["private_write"](directory/"run.stderr",p.stderr)
    check(p.returncode == 0 and b"WARNING:" not in p.stderr and b"ERROR:" not in p.stderr, "Review psql failure evidence")
    result = verify(p.stdout.decode("utf8"),tag)
    H["private_write"](directory/"verified.json", json.dumps(result,indent=2,allow_nan=False).encode())
    print("Automated checks passed. Review verbose vacuum output and possible concurrent autovacuum.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        raise SystemExit("Run unverified. Inspect the session, schema and private logs before any further DDL.")
