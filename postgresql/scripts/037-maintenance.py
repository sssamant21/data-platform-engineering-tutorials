"""Compare maintenance phases and retain the fixture until operator review."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
SQL = HERE.parent / "labs" / "sql"
STAGES = ("baseline","churn","analyzed","vacuumed")
ORDER = [phase+suffix for phase in STAGES for suffix in ("","_recent","_status")]
KEYS = {"orders_pkey":"1","orders_customer_time_idx":"2 4"}
COLUMNS = [("id",23),("customer_id",23),("status",25),("created_at",1184),("payload",25)]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate_identity(data, tag):
    check(re.fullmatch(r"ch037-[0-9a-f]{24}",tag) and data["tag"]==data["table_tag"]==tag
          and data["owner"]==data["table_owner"]=="lab_admin" and data["relations"]==3
          and data["triggers"]==data["inherits"]==0
          and data["columns"]==[[n,t,True,False] for n,t in COLUMNS], "Unexpected target")
    indexes = data["indexes"]
    check(set(indexes)==set(KEYS), "Unexpected indexes")
    ids = {data["table"]}
    for name,row in indexes.items():
        oid,valid,ready,live,primary,unique,keys,definition = row
        check(valid is ready is live is True and primary is unique is (name=="orders_pkey")
              and keys==KEYS[name] and "USING btree" in definition and oid not in ids,
              "Index definition or state")
        ids.add(oid)
    check(all(type(x) is int and x>0 for x in [*ids,data["schema"],data["db"]]), "Invalid OID")


def verify(raw, tag):
    lines = iter(raw.splitlines())
    check(next(lines,"")=="1","Connection guard")
    blocks = {}
    for line in lines:
        if line in ORDER:
            check(line not in blocks,"Repeated marker")
            blocks[line]=[]
        else:
            check(bool(blocks),"Unexpected preamble")
            blocks[next(reversed(blocks))].append(line)
    check(list(blocks)==ORDER,"Incomplete measurements")
    result = {}
    for phase in STAGES:
        row = json.loads("\n".join(blocks[phase]),object_pairs_hook=S["unique_pairs"],
                         parse_constant=S["reject_constant"])
        validate_identity(row["identity"],tag)
        if result:
            check(row["identity"]==result["baseline"]["identity"],"Object drift")
        expected = [100000,50,0,20000] if phase=="baseline" else [90000,45,20000,14000]
        check(row["truth"]==expected,"Fixture mismatch")
        for key in ("heap","indexes","total","live","dead","updates","hot","mods","slots","slots_with_xmin"):
            S["count"](row[key],key)
        check(min(row["heap"],row["indexes"])>0 and row["total"]>=row["heap"]+row["indexes"]
              and row["slots_with_xmin"]<=row["slots"],"Invalid measurement")
        for key in ("table_xid","table_mxid","db_xid","db_mxid"):
            check(type(row[key]) is int,"Missing age")
        for suffix,count in (("_recent",10),("_status",expected[2])):
            summary=S["parse"]("\n".join(blocks[phase+suffix]))
            root=summary["nodes"][0]
            check(root["actual_loops"]==1 and root["actual_rows_per_loop"]==count
                  and root["estimated_rows_per_invocation"] is not None
                  and "Shared Hit Blocks" in root["buffers_as_reported_inclusive"]
                  and summary["execution_time_ms"] is not None,"Plan mismatch")
            row[suffix[1:]]=summary
        result[phase]=row
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["run","cleanup"])
    parser.add_argument("--reviewed-tag")
    args=parser.parse_args()
    cleanup=args.action=="cleanup"
    check((cleanup and re.fullmatch(r"ch037-[0-9a-f]{24}",args.reviewed_tag or ""))
          or (not cleanup and args.reviewed_tag is None),"Missing or invalid review tag")
    root=Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start=H["admin_start"](root)
    tag=args.reviewed_tag if cleanup else "ch037-"+secrets.token_hex(12)
    directory=root/("evidence-"+tag)
    if not cleanup:
        directory.mkdir(mode=0o700)
    H["owned"](directory,directory=True,mode=0o700)
    print("Evidence",directory,"Run tag",tag,flush=True)
    params={"tag":tag}
    if cleanup:
        receipt=json.loads(H["read_owned"](directory/"verified.json",limit=1000000))
        check(receipt["start"]==start and receipt["tag"]==tag,"Stale receipt")
        identity=receipt["samples"]["vacuumed"]["identity"]
        validate_identity(identity,tag)
        params["expected"]=json.dumps(identity)
    gate=("SELECT 1 / CASE WHEN "+H["predicate"](root,"lab_admin")
          +f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
          +(" AND to_regnamespace('ch037') IS NOT NULL" if cleanup else
            " AND current_setting('track_counts')='on' AND to_regnamespace('ch037') IS NULL")
          +" THEN 1 ELSE 0 END;")
    cmd=H["args_for"](root,"lab_admin")
    for k,v in params.items():
        cmd+=["-v",k+"="+v]
    cmd+=["-c",gate]
    for phase in (["cleanup"] if cleanup else ["setup","investigate"]):
        cmd+=["-f",str(SQL/("037-"+phase+".sql"))]
    env=H["env_for"](root/"credentials.pgpass")
    env["PGAPPNAME"]=tag
    env["PGOPTIONS"]+=" -c statement_timeout=45s -c lock_timeout=2s -c transaction_timeout=90s"
    def save(name,data):
        H["private_write"](directory/(args.action+"."+name),data)
    save("attempt",start.encode())
    try:
        p=subprocess.run(cmd,env=env,capture_output=True,timeout=240)
    except subprocess.TimeoutExpired as exc:
        save("stdout",exc.stdout or b"")
        save("stderr",exc.stderr or b"")
        raise
    save("stdout",p.stdout)
    save("stderr",p.stderr)
    check(p.returncode==0 and b"WARNING:" not in p.stderr and b"ERROR:" not in p.stderr,"SQL failure")
    if cleanup:
        check(p.stdout.splitlines()==[b"1",b"t"],"Cleanup uncertain")
        save("verified",tag.encode())
        print("Schema removal confirmed.")
    else:
        samples=verify(p.stdout.decode(),tag)
        H["private_write"](directory/"verified.json",json.dumps(
            dict(tag=tag,start=start,samples=samples),indent=2,allow_nan=False).encode())
        print("Measurements checked. Fixture retained for review.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError):
        raise SystemExit("Unverified operation. Inspect private evidence and target state before further DDL.")
