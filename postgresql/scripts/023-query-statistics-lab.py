#!/usr/bin/env python3
"""Guarded synthetic pg_stat_statements lab; never use for production resets."""
import argparse
from decimal import Decimal, DecimalException
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys

HERE=Path(__file__).resolve().parent
H=runpy.run_path(str(HERE/"012-hba-lab.py"))
R=runpy.run_path(str(HERE/"023-query-window-rank.py"))
NAME="c023_queries"
TOKEN=re.compile(r"c023-[0-9a-f]{24}\Z")
BASENAME=re.compile(r"[A-Za-z0-9_-]+\.json\Z")
RESERVED={"run.json","provisioned.json","families.json","timeout-proof.json","reset-ack.json"}
POLICY={"compute_query_id":"on","track":"top","track_utility":"off",
        "track_planning":"off","save":"off"}
FAMILIES={"lookup":"SELECT length(payload) FROM c023_queries.items WHERE id=1;",
          "scan":"SELECT sum(length(payload)) FROM c023_queries.items WHERE grp=0;",
          "sleep":"SELECT pg_sleep(0.05);"}


def database(run):
    token=run["token"];oid=run["oid"]
    if not isinstance(token,str) or not TOKEN.fullmatch(token):
        raise ValueError("invalid lab token")
    R["integer"](oid,"database OID",1,2**32-1)
    return ("EXISTS (SELECT 1 FROM pg_database d WHERE d.datname='c023_queries' "
            f"AND d.oid={oid}::oid AND pg_get_userbyid(d.datdba)='lab_admin' "
            f"AND shobj_description(d.oid,'pg_database')='{token}' AND d.datallowconn AND NOT d.datistemplate)")


def role(run):
    R["integer"](run["role_oid"],"role OID",1,2**32-1)
    return f"EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lab_app' AND oid={run['role_oid']}::oid AND NOT rolsuper)"


def fixture(run):
    token=run["token"]
    if not TOKEN.fullmatch(token):
        raise ValueError("invalid lab token")
    R["integer"](run["extension_oid"],"extension OID",1,2**32-1)
    return ("EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            "WHERE n.nspname='c023_queries' AND c.relname='items' AND c.relkind='r' "
            "AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' AND obj_description(c.oid,'pg_class')='{token}') "
            "AND EXISTS (SELECT 1 FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace "
            f"WHERE e.extname='pg_stat_statements' AND e.oid={run['extension_oid']}::oid "
            "AND n.nspname='public' AND pg_get_userbyid(e.extowner)='lab_admin')")


def no_sessions(run,exclude_self=False):
    R["integer"](run["oid"],"database OID",1,2**32-1)
    return (f"NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datid={run['oid']}::oid"
            + (" AND pid<>pg_backend_pid()" if exclude_self else "") + ")")


def session(root,start,run,login,purpose,db=NAME,require_fixture=True,extra="TRUE"):
    if db not in (NAME,"ops_lab") or login not in ("lab_admin","lab_app","lab_observer"):
        raise ValueError("invalid lab target")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",start) or not TOKEN.fullmatch(run["token"]):
        raise ValueError("invalid primary/run identity")
    pred=H["predicate"](root,login,start=start).replace("current_database()='ops_lab'",f"current_database()='{db}'",1)
    pred+=f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if login!="lab_app":
        pred+=" AND current_setting('shared_preload_libraries')='pg_stat_statements'"
    for key,value in POLICY.items():
        setting=key if key=="compute_query_id" else "pg_stat_statements."+key
        pred+=f" AND current_setting('{setting}',true)='{value}'"
    if purpose=="create":
        pred+=" AND NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='c023_queries')"
    else:
        pred+=" AND "+database(run)+" AND "+role(run)
        if db==NAME and require_fixture:
            pred+=" AND "+fixture(run)
    pred+=" AND ("+extra+")"
    gate="SELECT 1 / CASE WHEN "+pred+" THEN 1 ELSE 0 END AS verified_lab;"
    args=H["args_for"](root,login)
    args[args.index("-d")+1]=db
    args+=["-v","ON_ERROR_ROLLBACK=off","-v","AUTOCOMMIT=on","-c",gate]
    env=H["env_for"](root/"credentials.pgpass")
    env["PGAPPNAME"]=f"{run['token']}-{purpose}"
    env["PGOPTIONS"]+=" -c timezone=UTC"
    if purpose in ("capture","inspect","explain","preflight"):
        env["PGOPTIONS"]+=" -c default_transaction_read_only=on"
    if login=="lab_app":
        env["PGOPTIONS"]+=" -c transaction_timeout=10s -c idle_in_transaction_session_timeout=10s"
    return args,env


def execute(root,start,run,login,purpose,commands,db=NAME,require_fixture=True,extra="TRUE",script=None):
    args,env=session(root,start,run,login,purpose,db,require_fixture,extra)
    for sql in commands:
        args+=["-c",sql]
    if script:
        args+=["-v",f"source_id={run['token']}","-f",str(script)]
    return subprocess.run(args,env=env,capture_output=True,text=True,timeout=45)


def lines(proc):
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def checked(*args,**kw):
    proc=execute(*args,**kw)
    out=lines(proc)
    if proc.returncode or proc.stderr.strip() or out[:1]!=["1"]:
        raise ValueError("guarded command incomplete; inspect without replay")
    return out[1:]


def provision(root,start,directory):
    directory.mkdir(mode=0o700)
    token="c023-"+secrets.token_hex(12)
    run={"token":token,"start":start}
    H["private_write"](directory/"run.json",json.dumps(run).encode())
    out=checked(root,start,run,"lab_admin","create",[
        "CREATE DATABASE c023_queries OWNER lab_admin TEMPLATE template0;",
        f"COMMENT ON DATABASE c023_queries IS '{token}';",
        "REVOKE CONNECT ON DATABASE c023_queries FROM PUBLIC;",
        "GRANT CONNECT ON DATABASE c023_queries TO lab_app,lab_observer;",
        "SELECT d.oid::bigint,r.oid::bigint FROM pg_database d CROSS JOIN pg_roles r "
        "WHERE d.datname='c023_queries' AND r.rolname='lab_app' AND NOT r.rolsuper "
        f"AND shobj_description(d.oid,'pg_database')='{token}' AND pg_get_userbyid(d.datdba)='lab_admin';"
    ],db="ops_lab",require_fixture=False)
    if len(out)!=1 or not re.fullmatch(r"[0-9]+\|[0-9]+",out[0]):
        raise ValueError("database/role OID receipt missing")
    run["oid"],run["role_oid"]=map(int,out[0].split("|"))
    sql=("BEGIN; CREATE EXTENSION pg_stat_statements WITH SCHEMA public; "
         "CREATE SCHEMA c023_queries AUTHORIZATION lab_admin; "
         "CREATE TABLE c023_queries.items(id integer PRIMARY KEY,grp integer,payload text); "
         f"COMMENT ON SCHEMA c023_queries IS '{token}'; COMMENT ON TABLE c023_queries.items IS '{token}'; "
         "INSERT INTO c023_queries.items SELECT i,i%100,repeat('x',512) FROM generate_series(1,5000) AS g(i); "
         "GRANT USAGE ON SCHEMA c023_queries TO lab_app; GRANT SELECT ON c023_queries.items TO lab_app; COMMIT;")
    out=checked(root,start,run,"lab_admin","provision",[sql,"ANALYZE c023_queries.items;",
        "SELECT e.oid::bigint FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace "
        "WHERE e.extname='pg_stat_statements' AND n.nspname='public' AND pg_get_userbyid(e.extowner)='lab_admin';"],
        require_fixture=False)
    if len(out)!=1 or not re.fullmatch(r"[0-9]+",out[0]):
        raise ValueError("extension OID receipt missing")
    run["extension_oid"]=int(out[0])
    database(run);role(run);fixture(run)
    H["private_write"](directory/"provisioned.json",json.dumps(run,indent=2).encode())
    print(f"Tagged database {NAME}, OID {run['oid']}; evidence {directory}")


def read_run(directory,start):
    H["owned"](directory,directory=True,mode=0o700)
    run=json.loads(H["read_owned"](directory/"provisioned.json"))
    origin=json.loads(H["read_owned"](directory/"run.json"))
    if (not isinstance(run,dict) or set(run)!={"token","start","oid","role_oid","extension_oid"}
            or origin!={"token":run["token"],"start":run["start"]} or run["start"]!=start):
        raise ValueError("invalid run or restarted primary")
    database(run);role(run);fixture(run)
    if os.path.lexists(directory/"cleaned"):
        raise ValueError("lab database already cleaned")
    return run


def sample_name(name):
    if not isinstance(name,str) or not BASENAME.fullmatch(name) or name in RESERVED:
        raise ValueError("sample requires fresh nonreserved .json basename")
    return name


def verify_sample(sample,run):
    R["index"](sample)
    if (sample["source_id"]!=run["token"] or sample["database_name"]!=NAME
            or sample["database_oid"]!=run["oid"] or sample["role_oid"]!=run["role_oid"]
            or sample["extension_oid"]!=run["extension_oid"]
            or sample["server_addr"]!="127.0.0.1" or sample["server_port"]!=55432 or sample["in_recovery"]
            or R["seconds_between"]("1970-01-01T00:00:00Z",sample["postmaster_start"])!=Decimal(run["start"])
            or any(sample["policy"][k]!=v for k,v in POLICY.items())):
        raise ValueError("sample does not match guarded database/role/extension/primary receipt")


def capture(root,start,run,directory,name):
    path=directory/sample_name(name)
    if os.path.lexists(path):
        raise ValueError("sample exists")
    out=checked(root,start,run,"lab_observer","capture",[],script=HERE/"023-query-statistics-snapshot.sql")
    if len(out)!=1:
        raise ValueError("expected one JSON sample")
    verify_sample(R["parse_sample"](out[0]),run)
    H["private_write"](path,(out[0]+"\n").encode())
    print(path)


def explain_id(root,start,run,sql):
    # EXPLAIN without ANALYZE executes no fixture statement; discard the plan.
    out=checked(root,start,run,"lab_app","explain",["EXPLAIN (VERBOSE, FORMAT JSON) "+sql])
    plan=json.loads("\n".join(out))
    ident=plan[0]["Query Identifier"]
    if type(ident) is not int or ident==0 or not -(2**63)<=ident<2**64:
        raise ValueError("EXPLAIN query identifier not established")
    return str(ident if ident<2**63 else ident-2**64)


def seed(root,start,run,directory):
    out=checked(root,start,run,"lab_app","seed",list(FAMILIES.values()))
    if out!=["512","25600"]:
        raise ValueError("unexpected fixture results")
    mapping={key:explain_id(root,start,run,sql) for key,sql in FAMILIES.items()}
    if len(set(mapping.values()))!=3:
        raise ValueError("query family IDs collide")
    path=directory/"families.json"
    if os.path.lexists(path):
        if json.loads(H["read_owned"](path))!=mapping:
            raise ValueError("family IDs changed; no automatic overwrite")
    else:
        H["private_write"](path,json.dumps(mapping,indent=2).encode())
    print(json.dumps(mapping,indent=2))


def workload(root,start,run):
    cmds=[f"SELECT length(payload) FROM c023_queries.items WHERE id={i};" for i in range(1,41)]
    cmds += [f"SELECT sum(length(payload)) FROM c023_queries.items WHERE grp={i};" for i in range(10)]
    cmds += [FAMILIES["sleep"]]*3
    out=checked(root,start,run,"lab_app","workload",cmds)
    if out!=["512"]*40+["25600"]*10:
        raise ValueError("fixture workload incomplete")
    print("Completed 40 lookups, 10 group scans, 3 sleeps.")


def failure(root,start,run,directory):
    path=directory/"timeout-proof.json"
    if os.path.lexists(path):
        raise ValueError("timeout receipt already exists")
    proc=execute(root,start,run,"lab_app","timeout",[
        "SET statement_timeout='100ms';","SELECT pg_sleep(2);"])
    if (proc.returncode!=1 or lines(proc)!=["1"]
            or not re.search(r"(?m)^ERROR:\s+57014:\s+canceling statement due to statement timeout\s*$",proc.stderr)
            or len(re.findall(r"(?m)^ERROR:",proc.stderr))!=1):
        raise ValueError("expected exact 57014 statement-timeout diagnostic not established")
    H["private_write"](path,json.dumps({"sqlstate":"57014","reason":"statement timeout"}).encode())
    print("Verified client 57014 statement timeout; check sleep family call delta separately.")


def reset(root,start,run,directory,name):
    sample=R["parse_sample"](H["read_owned"](directory/sample_name(name),limit=R["MAX_BYTES"]).decode())
    verify_sample(sample,run)
    if not sample["entries"]:
        raise ValueError("nonempty reviewed cohort required")
    stamp=R["time"](sample["sampled_at"]).isoformat()
    marker="NULL::timestamptz" if sample["global_reset"] is None else "'"+R["time"](sample["global_reset"]).isoformat()+"'::timestamptz"
    # This is a single use, scoped operation. No retry on an uncertain result.
    H["private_write"](directory/"reset-attempted",(name+"\n").encode())
    extra=no_sessions(run,exclude_self=True)
    expected=",".join(f"({e['queryid']}::bigint,{str(e['toplevel']).lower()}::boolean,"
                      f"'{R['time'](e['stats_since']).isoformat()}'::timestamptz,{e['calls']}::bigint)"
                      for e in sample["entries"])
    sql=("WITH expected(queryid,toplevel,stats_since,calls) AS (VALUES "+expected+"), "
         "actual AS MATERIALIZED (SELECT queryid,toplevel,stats_since,calls FROM public.pg_stat_statements(false) "
         f"WHERE dbid={run['oid']}::oid AND userid={run['role_oid']}::oid) "
         f"SELECT public.pg_stat_statements_reset(userid=>{run['role_oid']}::oid, dbid=>{run['oid']}::oid, "
         "queryid=>0::bigint,minmax_only=>false) FROM public.pg_stat_statements_info "
         f"WHERE dealloc={sample['dealloc']} AND stats_reset IS NOT DISTINCT FROM {marker} "
         f"AND clock_timestamp() BETWEEN '{stamp}'::timestamptz AND '{stamp}'::timestamptz+interval '300 seconds' "
         "AND NOT EXISTS ((SELECT * FROM expected EXCEPT SELECT * FROM actual) UNION ALL "
         "(SELECT * FROM actual EXCEPT SELECT * FROM expected)) "
         "AND current_database()='c023_queries' AND NOT pg_is_in_recovery() AND "
         +database(run)+" AND "+role(run)+" AND "+fixture(run)+" AND "+extra)
    out=checked(root,start,run,"lab_admin","reset",[sql],extra=extra)
    if len(out)!=1:
        raise ValueError("scoped reset not acknowledged")
    # psql text timestamptz uses a space and +00; validate rather than invent a receipt.
    from datetime import datetime
    at=datetime.fromisoformat(out[0])
    if at.tzinfo is None:
        raise ValueError("reset acknowledgement timestamp missing offset")
    H["private_write"](directory/"reset-ack.json",json.dumps({"sample":name,"reset_at":at.isoformat(),"database_oid":run["oid"],"role_oid":run["role_oid"]}).encode())
    print("Scoped reset acknowledged; verify captured new/departed entry epochs; never replay.")


def inspect(root,start,run):
    out=checked(root,start,run,"lab_admin","inspect",[
        f"SELECT pid,backend_start,application_name,state FROM pg_stat_activity WHERE datid={run['oid']}::oid ORDER BY pid;"
    ],db="ops_lab",require_fixture=False)
    print("pid|backend_start|application_name|state")
    for item in out: print(item)
    print("Target sessions:",len(out))


def cleanup(root,start,run,directory):
    out=checked(root,start,run,"lab_admin","cleanup",[
        "DROP DATABASE c023_queries;",
        f"SELECT NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='c023_queries' OR oid={run['oid']}::oid);"
    ],db="ops_lab",require_fixture=False,extra=no_sessions(run))
    if out!=["t"]:
        raise ValueError("database removal not established")
    H["private_write"](directory/"cleaned",(run["token"]+"\n").encode())
    print("Exact database removed. Restore Chapter 004 startup using the lifecycle controller.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["provision","seed","workload","capture","failure","reset","inspect","cleanup"])
    parser.add_argument("name",nargs="?")
    parser.add_argument("--confirm",choices=["yes"])
    ns=parser.parse_args()
    try:
        if ns.command in ("capture","reset"): sample_name(ns.name)
        elif ns.name is not None: raise ValueError("unexpected sample name")
        if (ns.command in ("reset","cleanup"))!=(ns.confirm=="yes"):
            raise ValueError("reset/cleanup require explicit --confirm yes")
        root=Path(os.environ.get("PG_LAB_ROOT",""))
        hba,_=H["guard"](root)
        if H["current_state"](H["read_owned"](hba))!="original":
            raise ValueError("restore original Chapter 004 HBA")
        H["check_client"](root)
        start=H["admin_start"](root)
        directory=root/"c023-evidence"
        if ns.command=="provision":
            provision(root,start,directory);return 0
        run=read_run(directory,start)
        if ns.command in ("seed","workload","failure"):
            # Preload is fixed for this primary epoch and hidden from lab_app.
            checked(root,start,run,"lab_observer","preflight",[])
        if ns.command=="seed": seed(root,start,run,directory)
        elif ns.command=="workload": workload(root,start,run)
        elif ns.command=="capture": capture(root,start,run,directory,ns.name)
        elif ns.command=="failure": failure(root,start,run,directory)
        elif ns.command=="reset": reset(root,start,run,directory,ns.name)
        elif ns.command=="inspect": inspect(root,start,run)
        else: cleanup(root,start,run,directory)
        return 0
    except (ValueError,OSError,KeyError,IndexError,TypeError,OverflowError,RecursionError,DecimalException,subprocess.TimeoutExpired) as exc:
        print(f"REFUSED/INCOMPLETE: {exc}; inspect fresh evidence",file=sys.stderr);return 2


if __name__=="__main__":
    sys.exit(main())
