"""Collect a bounded Chapter 034 lifecycle experiment on the Chapter 004 primary."""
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
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
SQL = HERE.parent / "labs" / "sql"
STAGES = "baseline payload churn vacuumed absent restored".split()
ORDER = [stage+suffix for stage in STAGES for suffix in ("_ordered","_status","")] + ["cleanup"]
PK, SHORT, LONG, STATUS = "events_pkey events_customer_idx events_customer_time_idx events_status_idx".split()
KEYS = {PK:"1", SHORT:"2", LONG:"2 3", STATUS:"4"}
COUNTERS = ("idx_scan","idx_tup_read","idx_tup_fetch")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def truth(stage):
    if stage in ("baseline","payload"):
        return [100000,20000,0,50,0 if stage=="baseline" else 10000]
    return [90000,14000,20000,45,10000]


def validate(sample, stage, tag, first):
    check(sample["tag"] == tag and sample["track"] == "on" and sample["truth"] == truth(stage),
          "Fixture or tracking mismatch")
    for field in ("start","db","table_oid","tag"):
        check(sample[field] == first[field], "Changed source")
    for field in ("start","at"):
        check(math.isfinite(sample[field]) and sample[field] > 0, "Clock")
    for field in ("db","table_oid","heap","total","updates","hot","deletes","dead_est","live_est"):
        S["count"](sample[field],field)
    check(sample["total"] >= sample["heap"] > 0 and sample["hot"] <= sample["updates"], "Table sample")
    rows = sample["indexes"]
    indexes = {r["name"]:r for r in rows}
    expected = set(KEYS) - ({STATUS} if stage=="absent" else set())
    check(set(indexes)==expected and len(rows)==len({r["oid"] for r in rows})==len(expected),
          "Unexpected indexes")
    original = {r["name"]:r for r in first["indexes"]}
    for name,r in indexes.items():
        check(all(r[k] is True for k in ("valid","ready","live","ordinary"))
              and all(r[k] is (name==PK) for k in ("is_pk","is_unique","constrained"))
              and r["keys"]==KEYS[name] and r["definition"]==original[name]["definition"]
              and r["definition"] and S["count"](r["bytes"],"bytes")>0
              and S["count"](r["oid"],"oid")>0, "Index drift")
        check((r["oid"] != original[name]["oid"]) == (stage=="restored" and name==STATUS),
              "Unexpected replacement")
        if name==STATUS:
            check(not r["replica_identity"] and not r["clustered"], "Protected index")
        for k in COUNTERS:
            S["count"](r[k],k)


def deltas(before, after):
    if before["reset"] != after["reset"] or after["at"] <= before["at"]:
        return {"unavailable":"reset or clock change"}
    def diff(a,b,fields):
        values = {k:b[k]-a[k] for k in fields}
        return values if min(values.values())>=0 else None
    table = diff(before,after,("updates","hot","deletes"))
    ratio = None
    if table and table["hot"] > table["updates"]:
        table = None
    if table and table["updates"]:
        ratio = table["hot"]/table["updates"]
    prev = {r["oid"]:r for r in before["indexes"]}
    changes = {}
    for r in after["indexes"]:
        old = prev.get(r["oid"])
        changes[r["name"]] = diff(old,r,COUNTERS) if old and old["name"]==r["name"] else None
    return {"observed_table_deltas":table,"hot_fraction":ratio,"observed_index_deltas":changes}


def verify(raw, tag):
    lines = iter(raw.splitlines())
    check(next(lines,"")=="1","Connection guard")
    blocks = {}
    for line in lines:
        if line in ORDER:
            check(line not in blocks,"Repeated evidence")
            blocks[line]=[]
        else:
            check(bool(blocks),"Unexpected output")
            blocks[next(reversed(blocks))].append(line)
    check(list(blocks)==ORDER and blocks["cleanup"]==["t"],"Incomplete evidence")
    result = {}
    first = previous = None
    for stage in STAGES:
        sample = json.loads("\n".join(blocks[stage]),object_pairs_hook=S["unique_pairs"],
                            parse_constant=S["reject_constant"])
        if first is None:
            first = sample
        validate(sample,stage,tag,first)
        entry = {"sample":sample,"deltas":deltas(previous,sample) if previous else None}
        for suffix,expected in (("_ordered",20),("_status",truth(stage)[1])):
            summary = S["parse"]("\n".join(blocks[stage+suffix]))
            root = summary["nodes"][0]
            check(root["actual_loops"]==1 and root["actual_rows_per_loop"]==expected
                  and summary["execution_time_ms"] is not None
                  and "Shared Hit Blocks" in root["buffers_as_reported_inclusive"],"Plan evidence")
            entry[suffix[1:]]=summary
        result[stage]=entry
        previous=sample
    return result


def main():
    root = Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    tag = "ch034-"+secrets.token_hex(12)
    directory = Path(tempfile.mkdtemp(prefix="evidence-034-",dir=root))
    print("Private evidence", directory, tag, flush=True)
    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root,"lab_admin")
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
            + " AND current_setting('track_counts')='on' AND to_regnamespace('ch034') IS NULL THEN 1 ELSE 0 END;")
    args = H["args_for"](root,"lab_admin")+["-v","tag="+tag,"-c",gate]
    for phase in ("setup","investigate","cleanup"):
        args += ["-f",str(SQL / ("034-"+phase+".sql"))]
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
    check(p.returncode == 0 and not p.stderr.strip(), "Review psql failure evidence")
    result = verify(p.stdout.decode("utf8"),tag)
    H["private_write"](directory/"verified.json", json.dumps(result,indent=2,allow_nan=False).encode())
    print("Automated checks passed. Review the raw plans and write a decision for each index.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        raise SystemExit("Run unverified. Inspect the session, schema and private logs before any further DDL.")
