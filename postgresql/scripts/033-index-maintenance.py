"""Chapter 033 standalone maintenance statements in one Chapter 004 lab session."""
from datetime import datetime
import json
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
ORDER = "source truth initial baseline ordinary concurrent rebuilt failure recovered final_plan result cleanup".split()
PK, CUSTOMER, CREATED, BAD = ("orders_pkey", "orders_customer_idx", "orders_created_idx",
                               "orders_status_unique_failure_idx")
KEYS = {PK:"1", CUSTOMER:"2", CREATED:"4", BAD:"3"}
SETS = {"initial":{PK}, "ordinary":{PK,CUSTOMER}, "concurrent":{PK,CUSTOMER,CREATED},
        "rebuilt":{PK,CUSTOMER,CREATED}, "failure":set(KEYS), "recovered":{PK,CUSTOMER,CREATED}}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def inventory(rows, phase, previous):
    items = {row["name"]:row for row in rows}
    check(len(rows) == len(items) and set(items) == SETS[phase], "Unexpected index set")
    check(len({int(row["idx"]) for row in rows}) == len(rows), "Duplicate index identity")
    for name, row in items.items():
        check(int(row["idx"]) > 0 and row["simple"] is True and row["live"] is True
              and row["keys"] == KEYS[name] and row["is_unique"] is (name in (PK,BAD))
              and row["is_pk"] is (name == PK) and row["constrained"] is (name == PK)
              and row["valid"] is (name != BAD) and type(row["ready"]) is bool
              and (name == BAD or (row["ready"] and row["bytes"] > 0))
              and row["definition"], "Unexpected index state")
        if name in previous:
            old = previous[name]
            check(row["definition"] == old["definition"] and
                  (int(row["idx"]) != int(old["idx"])) == (phase == "rebuilt" and name == CREATED),
                  "Unexpected identity or definition change")
    return items


def verify(raw, tag):
    lines = iter(raw.splitlines())
    check(next(lines, "") == "1", "Wrong target")
    blocks = {}
    for line in lines:
        if line in ORDER:
            check(line not in blocks, "Repeated marker")
            blocks[line] = []
        else:
            check(bool(blocks), "Unexpected preamble")
            blocks[next(reversed(blocks))].append(line)
    check(list(blocks) == ORDER, "Missing or reordered evidence")
    source = json.loads("\n".join(blocks["source"]))
    check(source[:2] == ["ops_lab","lab_admin"] and source[6:] == [tag]
          and all(int(i)>0 for i in source[2:6]), "Unexpected identity")
    check(json.loads("\n".join(blocks["truth"])) == [100000,20000,100,2], "Wrong fixture")
    previous = {}
    result = {"source":source}
    for phase in SETS:
        body = blocks[phase].copy()
        if phase != "initial":
            start = body.pop(0)
            if phase == "failure":
                check(body.pop(0) == "23505", "Expected unique violation")
            end = body.pop(0)
            check(datetime.fromisoformat(start) <= datetime.fromisoformat(end), "Clock order")
            result[phase+"_interval"] = [start,end]
        rows = json.loads("\n".join(body), object_pairs_hook=S["unique_pairs"])
        previous = inventory(rows, phase, previous)
        check(int(previous[PK]["idx"]) == int(source[5]), "Wrong primary key")
        result[phase] = previous
    for name in ("baseline","final_plan"):
        summary = S["parse"]("\n".join(blocks[name]))
        root = summary["nodes"][0]
        check(root["actual_loops"] == 1 and root["actual_rows_per_loop"] == 20
              and summary["execution_time_ms"] is not None
              and "Shared Hit Blocks" in root["buffers_as_reported_inclusive"], "Plan evidence")
        result[name] = summary
    check(json.loads("\n".join(blocks["result"])) == list(range(99042,80041,-1000)), "Wrong IDs")
    check(blocks["cleanup"] == ["t"], "Cleanup uncertain")
    return result


def main():
    root = Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    tag = "ch033-"+secrets.token_hex(12)
    directory = Path(tempfile.mkdtemp(prefix="evidence-033-",dir=root))
    print("Private evidence", directory, tag, flush=True)
    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root,"lab_admin")
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
            + " AND to_regnamespace('ch033') IS NULL THEN 1 ELSE 0 END;")
    args = H["args_for"](root,"lab_admin")+["-v","tag="+tag,"-c",gate]
    for phase in ("setup","investigate","cleanup"):
        args += ["-f",str(SQL / ("033-"+phase+".sql"))]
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
    check(p.returncode == 0 and b"23505" in p.stderr, "Review psql failure evidence")
    result = verify(p.stdout.decode("utf8"),tag)
    H["private_write"](directory/"verified.json", json.dumps(result,indent=2,allow_nan=False).encode())
    print("Automated checks passed. Inspect the expected error and review operational evidence.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        raise SystemExit("Run unverified. Inspect the session, schema and private logs before any further DDL.")
