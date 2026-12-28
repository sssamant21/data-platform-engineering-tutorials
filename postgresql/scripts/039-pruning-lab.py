"""Check the disposable Chapter 039 pruning experiment and record observed scan paths."""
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
ROUTING = {JAN:[44640,446], FEB:[40320,404], MAR:[35040,350]}
ROWS = {"unrefreshed":404,"analyzed":404,"indexed":404,"february":40320,"tenant":1200,
        "latest":20,"custom":40320,"generic":40320,"generic_january":44640}
COUNTS = {"custom_counts":[1,0],"generic_counts":[1,1],"generic_january_counts":[1,2]}
ORDER = ("routing unrefreshed analyzed inventory indexed february tenant latest custom "
         "custom_counts generic generic_counts generic_january generic_january_counts cleanup").split()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def inventory(data):
    check(set(data)==set(ROUTING) and len({x["index"] for x in data.values()})==3,"Missing leaf indexes")
    for month,name in enumerate(ROUTING,1):
        row=data[name]
        check(all(row[k] is True for k in ("valid","ready","live"))
              and row["keys"]=="3 2" and row["options"]=="0 3"
              and S["count"](row["bytes"],"bytes")>0
              and "USING btree" in row["definition"]
              and f"2026-{month:02d}-01 00:00:00+00" in row["bound"]
              and f"2026-{month+1:02d}-01 00:00:00+00" in row["bound"],"Unexpected bound or index")


def plan(label, raw):
    summary=S["parse"](raw)
    root=json.loads(raw)[0]["Plan"]
    check(root["Actual Loops"]==1 and root["Actual Rows"]==ROWS[label]
          and "Shared Hit Blocks" in root and "Shared Read Blocks" in root
          and summary["planning_time_ms"] is not None and summary["execution_time_ms"] is not None,
          "Incomplete plan or wrong cardinality")
    expected=set(ROUTING) if label=="tenant" else {JAN if label=="generic_january" else FEB}
    executed=set()
    tenant_rows = {}
    nodes=[]
    stack=[root]
    while stack:
        node=stack.pop()
        relation=node.get("Relation Name")
        loops=S["count"](node["Actual Loops"],"loops")
        removed=node.get("Subplans Removed")
        if removed is not None:
            S["count"](removed,"Subplans Removed")
        if relation and loops:
            executed.add(relation)
            # Only the unbounded tenant query has a fixed multi-leaf distribution.
            if label == "tenant":
                check(loops == 1 and relation not in tenant_rows, "Repeated tenant scan")
                tenant_rows[relation] = node["Actual Rows"]
        nodes.append({"type":node["Node Type"],"relation":relation,"loops":loops,
                      "index":node.get("Index Name"),"subplans_removed":removed})
        stack.extend(reversed(node.get("Plans",[])))
    check(executed==expected,"Unexpected executed partitions for "+label)
    if label == "tenant":
        check(tenant_rows == {k: v[1] for k, v in ROUTING.items()}, "Wrong tenant rows by leaf")
    return {"executed":sorted(executed),"paths":nodes,"summary":summary}


def verify(raw):
    lines=iter(raw.splitlines())
    check(next(lines,"")=="1","Connection guard")
    blocks={}
    for line in lines:
        if line in ORDER:
            check(line not in blocks,"Duplicate marker")
            blocks[line]=[]
        else:
            check(bool(blocks),"Unexpected preamble")
            blocks[next(reversed(blocks))].append(line)
    check(list(blocks)==ORDER and blocks["cleanup"]==["t"],"Incomplete evidence or rollback")
    result={}
    for key in ORDER[:-1]:
        data="\n".join(blocks[key])
        if key in ROWS:
            result[key]=plan(key,data)
        else:
            value=json.loads(data,object_pairs_hook=S["unique_pairs"],parse_constant=S["reject_constant"])
            if key=="inventory":
                inventory(value)
            else:
                check(value==(ROUTING if key=="routing" else COUNTS[key]),"Unexpected "+key)
            result[key]=value
    return result


def main():
    root = Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    tag = "ch039-"+os.urandom(12).hex()
    directory = Path(tempfile.mkdtemp(prefix="evidence-039-",dir=root))
    print("Private evidence", directory, tag, flush=True)
    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root,"lab_admin")
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
            + " AND current_setting('track_counts')='on' AND to_regnamespace('ch039') IS NULL THEN 1 ELSE 0 END;")
    args = H["args_for"](root,"lab_admin")+["-v","tag="+tag,"-c",gate]
    for phase in ("setup","investigate","cleanup"):
        args += ["-f",str(SQL / ("039-"+phase+".sql"))]
    env = H["env_for"](root/"credentials.pgpass")
    env["PGAPPNAME"] = tag
    env["PGOPTIONS"] += (" -c statement_timeout=45s -c lock_timeout=2s -c transaction_timeout=150s"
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
