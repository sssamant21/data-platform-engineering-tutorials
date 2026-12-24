#!/usr/bin/env python3
"""Chapter 026: guarded disposable fixture, bounded metadata capture and receipts."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SOURCE = "chapter004-primary-55432"
SETTINGS = {"track_counts", "track_activities", "track_io_timing", "track_wal_io_timing",
            "max_connections", "shared_buffers", "work_mem"}
COUNTERS = {"xact_commit", "xact_rollback", "blks_read", "blks_hit", "temp_files", "temp_bytes", "deadlocks"}
ACTOR_SUFFIXES = ("a", "b", "strong")
MAX_BYTES = 512 * 1024


def now():
    return datetime.now(timezone.utc).isoformat()


def json_bytes(value):
    return (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()


def private_json(path, value):
    H["private_write"](path, json_bytes(value))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError("Invalid JSON number")


def parse_json(raw):
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)


def timestamp(value, nullable=False):
    if nullable and value is None:
        return None
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("Invalid timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp needs timezone")
    return parsed.astimezone(timezone.utc)


def epoch_decimal(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,6})?", value):
        raise ValueError("Invalid postmaster epoch")
    return Decimal(value)


def uint(value, limit=2**63-1):
    return type(value) is int and 0 <= value <= limit


def counter(value):
    return isinstance(value, str) and bool(re.fullmatch(r"0|[1-9][0-9]{0,18}", value)) and int(value) <= 2**63-1


def source(root):
    H["guard"](root)
    H["check_client"](root)
    epoch = H["admin_start"](root)
    epoch_decimal(epoch)
    expression = ("json_build_object('database_oid',(SELECT oid::bigint FROM pg_database "
                  "WHERE datname=current_database()),'server_version_num',"
                  "current_setting('server_version_num')::int)")
    raw = H["admin_value"](root, expression, epoch)
    result = parse_json(raw)
    if (not uint(result["database_oid"],2**32-1) or not result["database_oid"]
            or not uint(result["server_version_num"],189999) or result["server_version_num"] < 180000):
        raise ValueError("Unexpected database or server version identity")
    return dict(source_id=SOURCE, epoch=epoch, **result)


def root_evidence(root):
    parent = root / "c026-evidence"
    parent.mkdir(mode=0o700, exist_ok=True)
    H["owned"](parent, directory=True, mode=0o700)
    return parent


def token_ok(token):
    return isinstance(token, str) and bool(re.fullmatch(r"c026-[0-9a-f]{24}", token))


def read_run(parent, identity):
    run = parse_json(H["read_owned"](parent / "run.json"))
    if (run["identity"] != identity or not token_ok(run["token"])
            or not uint(run["schema_oid"],2**32-1) or not run["schema_oid"]
            or not uint(run["table_oid"],2**32-1) or not run["table_oid"]
            or os.path.lexists(parent / "cleaned.json")):
        raise ValueError("Invalid, cleaned or different-epoch fixture receipt")
    attempt = parse_json(H["read_owned"](parent / "provision-attempt.json"))
    if attempt != {"identity": identity, "token": run["token"]}:
        raise ValueError("Fixture attempt/receipt mismatch")
    return run


def fixture_predicate(run, require_oids=True):
    token = run["token"]
    if not token_ok(token):
        raise ValueError("Invalid run token")
    pred = ("EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            "WHERE n.nspname='c026_triage' AND c.relname='probe' AND c.relkind='r' "
            "AND c.relpersistence='p' AND pg_get_userbyid(n.nspowner)='lab_admin' "
            "AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}'")
    if require_oids:
        for name in ("schema_oid", "table_oid"):
            if not uint(run[name],2**32-1) or not run[name]:
                raise ValueError("Invalid fixture OID")
        pred += f" AND n.oid={run['schema_oid']}::oid AND c.oid={run['table_oid']}::oid"
    return pred + ")"


def actor_labels(run):
    if not token_ok(run["token"]):
        raise ValueError("Invalid fixture token")
    return ",".join("'" + run["token"] + "-" + s + "'" for s in ACTOR_SUFFIXES)


def no_active_actors(run, require_closed):
    extra = "" if require_closed else " AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle')"
    return ("NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
            "AND pid<>pg_backend_pid() "
            f"AND application_name IN ({actor_labels(run)}){extra})")


def session(root, identity, role, purpose, run=None):
    roles={"provision":"lab_admin","cleanup":"lab_admin","collect":"lab_observer","data":"lab_observer",
           **dict.fromkeys(ACTOR_SUFFIXES,"lab_app")}
    if roles.get(purpose)!=role or identity["source_id"]!=SOURCE:
        raise ValueError("Unrecognized role/purpose/source contract")
    epoch = identity["epoch"]
    epoch_decimal(epoch)
    oid, version = identity["database_oid"], identity["server_version_num"]
    if not uint(oid,2**32-1) or not oid or not uint(version,189999) or version < 180000:
        raise ValueError("Invalid source identity")
    pred = H["predicate"](root, role, start=epoch)
    pred += (f" AND extract(epoch FROM pg_postmaster_start_time())::text='{epoch}' "
             f"AND current_setting('server_version_num')::int={version} "
             f"AND (SELECT oid FROM pg_database WHERE datname=current_database())={oid}::oid")
    if purpose == "provision":
        pred += " AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c026_triage')"
    if purpose in ("collect", "data"):
        pred += (" AND pg_has_role(current_user,'pg_read_all_stats','USAGE') "
                 "AND pg_has_role(current_user,'pg_read_all_settings','USAGE')")
    if purpose in (*ACTOR_SUFFIXES,"data","cleanup"):
        pred += " AND " + fixture_predicate(run)
    if purpose in ACTOR_SUFFIXES:
        pred += (" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
                 f"AND application_name='{run['token']}-{purpose}' AND pid<>pg_backend_pid())")
        if purpose == "strong":
            pred += " AND " + no_active_actors(run, False)
    if purpose in ("data","cleanup"):
        pred += " AND " + no_active_actors(run, purpose=="cleanup")
    gate = "SELECT 1 / CASE WHEN (" + pred + ") THEN 1 ELSE 0 END;"
    args = H["args_for"](root, role) + ["-c",gate]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "c026-" + purpose if purpose not in ACTOR_SUFFIXES else run["token"]+"-"+purpose
    env["PGOPTIONS"] = "-c search_path=pg_catalog -c statement_timeout=3s -c lock_timeout=500ms -c transaction_timeout=6s"
    if purpose in ("collect","data"):
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    elif purpose in ACTOR_SUFFIXES:
        args.remove("-qAt")
        args += ["-v","ON_ERROR_ROLLBACK=off","-v","AUTOCOMMIT=on"]
        env["PGOPTIONS"] = ("-c search_path=pg_catalog -c statement_timeout=45s -c lock_timeout=30s "
                            "-c transaction_timeout=120s -c idle_in_transaction_session_timeout=90s")
    return args,env


def fixed(root, identity, role, purpose, commands, run=None):
    args,env = session(root,identity,role,purpose,run)
    proc = subprocess.run(args+["-f","-"],input=commands,env=env,capture_output=True,text=True,timeout=12)
    lines = proc.stdout.splitlines()
    if proc.returncode or proc.stderr.strip() or len(lines)!=2 or lines[0]!="1":
        raise ValueError("Guarded SQL failed or response incomplete; inspect fixture privately")
    return lines[1]


def provision(root, identity, parent):
    token = "c026-"+secrets.token_hex(12)
    attempt = {"identity":identity,"token":token}
    H["private_write"](parent/"provision-attempt.json",json_bytes(attempt))
    commands = f"""BEGIN;
CREATE SCHEMA c026_triage AUTHORIZATION lab_admin;
COMMENT ON SCHEMA c026_triage IS '{token}';
CREATE TABLE c026_triage.probe (id integer PRIMARY KEY, value integer NOT NULL);
COMMENT ON TABLE c026_triage.probe IS '{token}';
REVOKE ALL ON SCHEMA c026_triage FROM PUBLIC;
REVOKE ALL ON c026_triage.probe FROM PUBLIC;
INSERT INTO c026_triage.probe VALUES (1,100);
GRANT USAGE ON SCHEMA c026_triage TO lab_app,lab_observer;
GRANT SELECT,UPDATE ON c026_triage.probe TO lab_app;
GRANT SELECT ON c026_triage.probe TO lab_observer;
SELECT json_build_object('schema_oid',n.oid::bigint,'table_oid',c.oid::bigint)
FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
WHERE n.nspname='c026_triage' AND c.relname='probe';
COMMIT;
"""
    ids = parse_json(fixed(root,identity,"lab_admin","provision",commands))
    if set(ids)!={"schema_oid","table_oid"}:
        raise ValueError("Invalid provision receipt")
    run = dict(attempt,**ids)
    predicate = fixture_predicate(run)
    if H["admin_value"](root,"CASE WHEN "+predicate+" THEN 'verified' ELSE 'wrong' END",identity["epoch"])!="verified":
        raise ValueError("Committed fixture identity not verified")
    private_json(parent/"run.json",run)
    print("Tagged disposable fixture created; actor labels:",token+"-a,",token+"-b,",token+"-strong")


def actor(root, identity, run, purpose):
    if not sys.stdin.isatty():
        raise ValueError("Use a separate interactive terminal for each actor")
    args,env=session(root,identity,"lab_app",purpose,run)
    return subprocess.run(args+["-f","-"],env=env).returncode


def check_data(root, identity, run):
    value=fixed(root,identity,"lab_observer","data","SELECT value FROM c026_triage.probe WHERE id=1;\n",run)
    if value!="100":
        raise ValueError("Fixture recovery value is not 100")
    print("Verified fixture value 100; no tagged open transactions.")


def cleanup(root, identity, parent, run):
    commands=("BEGIN;\nLOCK TABLE c026_triage.probe IN ACCESS EXCLUSIVE MODE;\n"
              "SELECT 1 / CASE WHEN "+fixture_predicate(run)+" AND "+no_active_actors(run,True)
              +" THEN 1 ELSE 0 END;\nDROP TABLE c026_triage.probe;\nDROP SCHEMA c026_triage;\nCOMMIT;\n")
    # fixed() expects exactly the initial identity gate and final protected gate.
    if fixed(root,identity,"lab_admin","cleanup",commands,run)!="1":
        raise ValueError("Cleanup transaction not acknowledged")
    if H["admin_value"](root,"NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c026_triage')",
                        identity["epoch"])!="t":
        raise ValueError("Fixture removal not verified")
    private_json(parent/"cleaned.json",{"identity":identity,"token":run["token"],"removed_at":now()})
    print("Exact fixture removed; no CASCADE or session signals.")


def validate_sample(sample, identity):
    expected_keys={"schema_version","source_id","activity_observed_at","sampled_at","statistics_snapshot_at",
                   "server_addr","server_port","server_version_num","postmaster_start","postmaster_epoch",
                   "in_recovery","role","session_role","database","observer_settings","session_cohort_clipped",
                   "selected_session_count","blocker_lookup_count","blocker_lookup_budget","blocker_id_budget",
                   "sessions","prepared_transactions_in_database"}
    if (set(sample)!=expected_keys or type(sample["schema_version"]) is not int or sample["schema_version"]!=2
            or sample["source_id"]!=identity["source_id"] or sample["server_addr"]!="127.0.0.1"
            or type(sample["server_port"]) is not int or sample["server_port"]!=55432 or sample["in_recovery"] is not False
            or sample["role"]!="lab_observer" or sample["session_role"]!="lab_observer"
            or type(sample["server_version_num"]) is not int or sample["server_version_num"]!=identity["server_version_num"]
            or epoch_decimal(sample["postmaster_epoch"])!=epoch_decimal(identity["epoch"])):
        raise ValueError("Snapshot source/schema mismatch")
    # Verify independently formatted timestamp against the authenticated epoch.
    delta=timestamp(sample["postmaster_start"])-datetime(1970,1,1,tzinfo=timezone.utc)
    if Decimal(delta.days*86400+delta.seconds)+Decimal(delta.microseconds)/1000000!=epoch_decimal(identity["epoch"]):
        raise ValueError("Postmaster timestamp/epoch mismatch")
    observed=timestamp(sample["activity_observed_at"])
    sampled=timestamp(sample["sampled_at"])
    if observed>sampled:
        raise ValueError("Clock ordering invalid")
    timestamp(sample["statistics_snapshot_at"],True)
    db=sample["database"]
    if (set(db)!={"datid","datname","stats_reset","numbackends",*COUNTERS}
            or type(db["datid"]) is not int or db["datid"]!=identity["database_oid"]
            or db["datname"]!="ops_lab" or not uint(db["numbackends"],2**31-1)
            or any(not counter(db[k]) for k in COUNTERS)):
        raise ValueError("Database field contract mismatch")
    timestamp(db["stats_reset"],True)
    settings=sample["observer_settings"]
    if set(settings)!=SETTINGS or any(set(v)!={"setting","unit"} or not isinstance(v["setting"],str)
            or (v["unit"] is not None and not isinstance(v["unit"],str)) for v in settings.values()):
        raise ValueError("Unexpected observer settings")
    rows=sample["sessions"]
    if (not isinstance(rows,list) or len(rows)>50 or type(sample["session_cohort_clipped"]) is not bool
            or type(sample["selected_session_count"]) is not int or sample["selected_session_count"]!=len(rows)
            or sample["session_cohort_clipped"] and len(rows)!=50
            or type(sample["blocker_lookup_budget"]) is not int or sample["blocker_lookup_budget"]!=10
            or type(sample["blocker_id_budget"]) is not int or sample["blocker_id_budget"]!=20
            or not uint(sample["blocker_lookup_count"],10)
            or not uint(sample["prepared_transactions_in_database"],2**31-1)):
        raise ValueError("Invalid session collection bounds")
    seen=set()
    lookups=0
    lock_waiters=0
    keys={"pid","backend_start","usename","application_name","state","xact_start","query_start","state_change",
          "wait_event_type","wait_event","query_id","backend_xid","backend_xmin","transaction_age_ms",
          "active_age_ms","idle_age_ms","blocker_pids","distinct_blocker_count","blocker_ids_clipped","blocker_status"}
    for row in rows:
        pid=row["pid"]
        if set(row)!=keys or not uint(pid,2**31-1) or not pid or pid in seen:
            raise ValueError("Invalid session identity")
        seen.add(pid)
        for k in ("backend_start","xact_start","query_start","state_change"):
            timestamp(row[k],k!="backend_start")
        for k in ("usename","application_name","state","wait_event_type","wait_event"):
            if row[k] is not None and (not isinstance(row[k],str) or len(row[k])>128):
                raise ValueError("Invalid session metadata")
        for k in ("transaction_age_ms","active_age_ms","idle_age_ms"):
            v=row[k]
            if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0):
                raise ValueError("Invalid session age")
        for age,origin,applicable in (
                ("transaction_age_ms","xact_start",True),
                ("active_age_ms","query_start",row["state"]=="active"),
                ("idle_age_ms","state_change",(row["state"] or "").startswith("idle"))):
            origin_time=timestamp(row[origin],True)
            expected=None
            if applicable and origin_time is not None and origin_time<=observed:
                d=observed-origin_time
                expected=Decimal(d.days*86400+d.seconds)*1000+Decimal(d.microseconds)/1000
            if (expected is None and row[age] is not None or expected is not None and
                    (row[age] is None or abs(Decimal(str(row[age]))-expected)>Decimal("0.001"))):
                raise ValueError("Age and captured clock disagree")
        if row["state"]!="active" and row["active_age_ms"] is not None:
            raise ValueError("Inactive row has active age")
        if not (row["state"] or "").startswith("idle") and row["idle_age_ms"] is not None:
            raise ValueError("Non-idle row has idle age")
        if row["xact_start"] is None and row["transaction_age_ms"] is not None:
            raise ValueError("Transaction age without transaction")
        if row["query_id"] is not None and (not isinstance(row["query_id"],str)
                or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,18})",row["query_id"])
                or not -(2**63)<=int(row["query_id"])<2**63):
            raise ValueError("Invalid query identifier")
        for k in ("backend_xid","backend_xmin"):
            if row[k] is not None and (not isinstance(row[k],str) or not row[k].isdigit()
                    or len(row[k])>10 or int(row[k])>2**32-1):
                raise ValueError("Invalid transaction identifier")
        status=row["blocker_status"]
        pids,count,clipped=row["blocker_pids"],row["distinct_blocker_count"],row["blocker_ids_clipped"]
        lock_wait=row["state"]=="active" and row["wait_event_type"]=="Lock"
        lock_waiters+=int(lock_wait)
        if status in ("NOT_OBSERVED_LOCK_WAIT","SKIPPED_BUDGET"):
            if any(v is not None for v in (pids,count,clipped)) or lock_wait!=(status=="SKIPPED_BUDGET"):
                raise ValueError("Unprobed blocker state is inconsistent")
        elif status in ("LOOKUP_EMPTY_OR_CHANGED","LOOKUP_NONEMPTY"):
            lookups+=1
            if (not lock_wait or not isinstance(pids,list) or len(pids)>20
                    or any(not uint(p,2**31-1) for p in pids)
                    or pids!=sorted(set(pids)) or not uint(count,2**31-1)
                    or type(clipped) is not bool or clipped!=(count>20)
                    or len(pids)!=min(count,20) or (status=="LOOKUP_NONEMPTY")!=(count>0)):
                raise ValueError("Invalid bounded blocker observation")
        else:
            raise ValueError("Unknown blocker status")
    if lookups!=sample["blocker_lookup_count"] or lookups!=min(lock_waiters,10):
        raise ValueError("Blocker lookup count mismatch")
    return sample


def captured(args,env,timeout):
    started=now()
    try:
        proc=subprocess.run(args,env=env,capture_output=True,timeout=timeout)
        stdout,stderr=proc.stdout,proc.stderr
        status={"outcome":"exited","exit_code":proc.returncode}
    except subprocess.TimeoutExpired as exc:
        stdout,stderr=exc.stdout or b"",exc.stderr or b""
        status={"outcome":"deadline","exit_code":None}
    except FileNotFoundError:
        stdout,stderr=b"",b"Optional executable unavailable.\n"
        status={"outcome":"unavailable","exit_code":None}
    except OSError:
        stdout,stderr=b"",b"Process could not be started.\n"
        status={"outcome":"spawn_failed","exit_code":None}
    status.update(started_at=started,completed_at=now(),
                  stdout_truncated=len(stdout)>MAX_BYTES,stderr_truncated=len(stderr)>MAX_BYTES)
    return status,stdout[:MAX_BYTES],stderr[:MAX_BYTES]


def evidence_file(bundle,name,data):
    H["private_write"](bundle/name,data)
    return {"file":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}


def collect(root, identity, parent, label):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",label):
        raise ValueError("Simple bounded label required")
    run_token=None
    if os.path.lexists(parent/"run.json") and not os.path.lexists(parent/"cleaned.json"):
        run_token=read_run(parent,identity)["token"]
    bundle=Path(tempfile.mkdtemp(prefix=label+".",dir=parent))
    manifest=dict(schema_version=2,label=label,source=identity,run_token=run_token,started_at=now(),captures={})
    args,env=session(root,identity,"lab_observer","collect")
    status,stdout,stderr=captured(args+["-f",str(HERE/"026-triage-snapshot.sql")],env,8)
    status["stdout"]=evidence_file(bundle,"database.stdout",stdout)
    status["stderr"]=evidence_file(bundle,"database.stderr",stderr)
    status["validation"]="NOT_RUN"
    valid=False
    if status["outcome"]=="exited" and status["exit_code"]==0 and not status["stdout_truncated"] and not status["stderr_truncated"]:
        try:
            lines=stdout.decode("utf-8").splitlines()
            if len(lines)!=2 or lines[0]!="1" or stderr.strip():
                raise ValueError("Missing gate or unexpected SQL output")
            sample=validate_sample(parse_json(lines[1]),identity)
            status["validated_json"]=evidence_file(bundle,"database.json",json_bytes(sample))
            status["validation"]="PASSED"
            valid=True
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError,RecursionError):
            status["validation"]="FAILED"
    manifest["captures"]["database"]=status
    host_env={"PATH":os.environ["PATH"],"HOME":os.environ["HOME"],"LC_ALL":"C"}
    commands={"filesystem":["df","-P",str(root/"primary")],
              "vmstat":["vmstat","1","3"],
              "processes":["ps","-C","postgres","-o","pid,ppid,comm,pcpu,pmem,etime"]}
    for name,command in commands.items():
        state,out,err=captured(command,host_env,5)
        state["stdout"]=evidence_file(bundle,name+".txt",out)
        state["stderr"]=evidence_file(bundle,name+".stderr",err)
        manifest["captures"][name]=state
    manifest.update(completed_at=now(),database_valid=valid,
                    host_scope="Collector namespace; filesystem of primary data directory only; ps includes visible postgres processes.")
    private_json(bundle/"manifest.json",manifest)
    print(bundle)
    if not valid:
        print("Database evidence incomplete; inspect the private manifest.",file=sys.stderr)
    return 0 if valid else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("provision","a","b","strong","data","cleanup","collect"))
    parser.add_argument("label",nargs="?")
    ns=parser.parse_args()
    os.umask(0o077)
    try:
        if (ns.action=="collect")!=(ns.label is not None):
            raise ValueError("Only collect requires a label")
        root=Path(os.environ.get("PG_LAB_ROOT",""))
        identity=source(root)
        parent=root_evidence(root)
        if ns.action=="collect":
            return collect(root,identity,parent,ns.label)
        if ns.action=="provision":
            provision(root,identity,parent)
        else:
            run=read_run(parent,identity)
            if ns.action in ACTOR_SUFFIXES:
                return actor(root,identity,run,ns.action)
            if ns.action=="data":
                check_data(root,identity,run)
            elif ns.action=="cleanup":
                cleanup(root,identity,parent,run)
        return 0
    except (ValueError,OSError,KeyError,TypeError,AttributeError,OverflowError,RecursionError,subprocess.TimeoutExpired):
        print("Chapter 026 action refused/failed; preserve private evidence and inspect only the disposable lab.",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
