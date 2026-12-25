"""Verify the Chapter 038 transaction, partition tree and observed leaf scans."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
SQL = HERE.parent / "labs" / "sql"
JAN, FEB, MAR = ("events_2026_01","events_2026_02","events_2026_03")
COUNTS = {JAN:4464,FEB:4032,MAR:504}
ORDER = ["initial","february","all_months","detached","gap_rejected","restored","cleanup"]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sample(row, detached, first):
    expected = dict(COUNTS)
    if detached:
        del expected[FEB]
    check(row["key"]=="RANGE (event_time)" and row["parent_oid"]==first["parent_oid"]
          and row["attached"]==sorted(expected) and row["routing"]==expected
          and row["parent_count"]==sum(expected.values()) and row["february"]==4032
          and row["verified_rows"]==9000, "Wrong routing, key or row contents")
    leaves = row["leaves"]
    check(set(leaves)==set(COUNTS),"Unexpected physical tables")
    ids = {row["parent_oid"]}
    for month,name in enumerate(COUNTS,1):
        leaf = leaves[name]
        check(leaf["oid"]==first["leaves"][name]["oid"] and leaf["oid"] not in ids
              and leaf["heap"]>0 and leaf["partition"] is (name in expected),"Leaf drift")
        ids.add(leaf["oid"])
        bound = leaf["bound"]
        if name in expected:
            check(bound==first["leaves"][name]["bound"] and isinstance(bound,str)
                  and f"2026-{month:02d}-01 00:00:00+00" in bound
                  and f"2026-{month+1:02d}-01 00:00:00+00" in bound, "Wrong range")
        else:
            check(bound is None,"Detached table still has a partition bound")
    indexes = row["indexes"]
    by_key = {(r["table_name"],r["primary"]):r for r in indexes}
    check(len(indexes)==len(by_key)==8 and len({r["oid"] for r in indexes})==8,"Index inventory")
    for table in ["events",*COUNTS]:
        for pk in (True,False):
            idx = by_key[(table,pk)]
            parent = by_key[("events",pk)]["oid"] if table in expected else None
            check(idx["parent"]==parent and idx["keys"]==("1 2" if pk else "3 2")
                  and idx["unique"] is pk and idx["definition"]
                  and all(idx[k] is True for k in ("valid","ready","live")), "Index attachment or flags")


def plan(raw, expected):
    summary = S["parse"](raw)
    root = json.loads(raw)[0]["Plan"]
    check(root["Actual Loops"]==1 and root["Actual Rows"]==sum(expected.values())
          and "Shared Hit Blocks" in root and summary["execution_time_ms"] is not None
          and summary["planning_time_ms"] is not None,"Incomplete plan")
    stack,scanned = [root],{}
    while stack:
        node = stack.pop()
        if "Relation Name" in node and node.get("Actual Loops",0)>0:
            # The fixed serial queries read each selected leaf once, without LIMIT.
            leaf = node["Relation Name"]
            check(leaf not in scanned and node["Actual Loops"] == 1, "Repeated leaf scan")
            scanned[leaf] = node["Actual Rows"]
        stack.extend(node.get("Plans",[]))
    check(scanned == expected, "Unexpected executed leaf set or leaf row count")
    return {"executed_leaves":sorted(scanned),"leaf_rows":scanned,"summary":summary}


def verify(raw):
    lines=iter(raw.splitlines())
    check(next(lines,"")=="1","Connection guard")
    blocks={}
    for line in lines:
        if line in ORDER:
            check(line not in blocks,"Duplicate evidence")
            blocks[line]=[]
        else:
            check(bool(blocks),"Unexpected preamble")
            blocks[next(reversed(blocks))].append(line)
    check(list(blocks)==ORDER and blocks["cleanup"]==["t"] and blocks["gap_rejected"]==["0"],
          "Missing evidence, gap or rollback failure")
    result={}
    for name in ("initial","detached","restored"):
        row=json.loads("\n".join(blocks[name]),object_pairs_hook=S["unique_pairs"],
                       parse_constant=S["reject_constant"])
        result[name]=row
        sample(row,name=="detached",result["initial"])
    for name,expected in [("february",{FEB:4032}),("all_months",COUNTS)]:
        result[name]=plan("\n".join(blocks[name]),expected)
    return result


def main():
    root = Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    tag = "ch038-"+os.urandom(12).hex()
    directory = Path(tempfile.mkdtemp(prefix="evidence-038-",dir=root))
    print("Private evidence", directory, tag, flush=True)
    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root,"lab_admin")
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
            + " AND current_setting('track_counts')='on' AND to_regnamespace('ch038') IS NULL THEN 1 ELSE 0 END;")
    args = H["args_for"](root,"lab_admin")+["-v","tag="+tag,"-c",gate]
    for phase in ("setup","investigate","cleanup"):
        args += ["-f",str(SQL / ("038-"+phase+".sql"))]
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
    result = verify(p.stdout.decode("utf8"))
    H["private_write"](directory/"verified.json", json.dumps(result,indent=2,allow_nan=False).encode())
    print("Automated checks passed. Rollback confirmed. Review the recorded leaf scans and bounds.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        raise SystemExit("Run unverified. Inspect the session, schema and private logs before any further DDL.")
