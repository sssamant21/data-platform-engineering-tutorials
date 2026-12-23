#!/usr/bin/env python3
"""Guarded fixed Chapter 029 Linux resource experiment; disposable primary only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
PHASES = ("baseline", "sleep", "cpu", "lock", "spill-low", "spill-high")
EXTERNAL_PHASES = ("c030-baseline","c030-incident","c030-recovered")
DB_COUNTS = ("blks_read", "blks_hit", "temp_files", "temp_bytes", "deadlocks")
IO_COUNTS = ("reads", "read_bytes", "writes", "write_bytes", "extends", "extend_bytes",
             "hits", "evictions", "reuses", "writebacks", "fsyncs")
CHECK_COUNTS = ("num_timed", "num_requested", "num_done", "buffers_written", "slru_written")
WAL_COUNTS = ("wal_records", "wal_fpi", "wal_bytes", "wal_buffers_full")
IDENTITY = """jsonb_build_object('db_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
 'version',current_setting('server_version_num')::integer)"""
CATALOG = """(SELECT jsonb_build_object(
 'oid',n.oid::bigint,'owner',pg_get_userbyid(n.nspowner),'tag',obj_description(n.oid,'pg_namespace'),
 'relations',(SELECT jsonb_object_agg(c.relname,jsonb_build_object(
 'oid',c.oid::bigint,'kind',c.relkind,'owner',pg_get_userbyid(c.relowner),
 'tag',obj_description(c.oid,'pg_class'),'persistence',c.relpersistence,
 'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,'acl',c.relacl,
 'attributes',(SELECT jsonb_agg(jsonb_build_array(a.attnum,a.attname,a.atttypid::bigint,
   a.attnotnull,a.attisdropped,a.attgenerated,a.attidentity) ORDER BY a.attnum)
   FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0),
 'index',(SELECT to_jsonb(i) FROM pg_index i WHERE i.indexrelid=c.oid),
 'triggers',(SELECT count(*) FROM pg_trigger t WHERE t.tgrelid=c.oid),
 'rules',(SELECT count(*) FROM pg_rewrite r WHERE r.ev_class=c.oid),
 'inheritance',(SELECT count(*) FROM pg_inherits i WHERE i.inhrelid=c.oid OR i.inhparent=c.oid)))
 FROM pg_class c WHERE c.relnamespace=n.oid))
 FROM pg_namespace n WHERE n.nspname='c029_resources')"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def clock(value):
    require(isinstance(value, str), "Missing clock")
    dt = datetime.fromisoformat(value)
    require(dt.tzinfo is not None, "Clock has no timezone")
    return dt


def validate_catalog(cat, tag):
    require(isinstance(cat, dict) and re.fullmatch(r"c029-[0-9a-f]{24}", tag)
            and type(cat["oid"]) is int and cat["owner"] == "lab_admin" and cat["tag"] == tag,
            "Invalid schema identity")
    rels = cat["relations"]
    require(set(rels) == {"lock_probe", "lock_probe_pkey"}, "Unexpected relation set")
    for name, kind in (("lock_probe", "r"), ("lock_probe_pkey", "i")):
        obj = rels[name]
        require(type(obj["oid"]) is int and obj["kind"] == kind and obj["owner"] == "lab_admin"
                and obj["tag"] == tag and obj["persistence"] == "p" and not obj["rls"]
                and not obj["force_rls"] and not any(obj[k] for k in ("triggers","rules","inheritance")),
                "Unexpected fixture metadata")


def numeric_count(value):
    return type(value) is int and value >= 0


def check_row(row, fields):
    require(isinstance(row, dict) and "stats_reset" in row, "Missing counter row or reset field")
    if row["stats_reset"] is not None:
        clock(row["stats_reset"])
    for field in fields:
        require(field in row and (row[field] is None or numeric_count(row[field])), "Invalid counter")


def io_key(row):
    key = tuple(row[k] for k in ("backend_type","object","context"))
    require(all(isinstance(x,str) and x for x in key) and key[1] in ("relation","temp relation","wal"),
            "Invalid I/O key")
    return key


def validate_sample(s, identity, epoch):
    require(s["schema_version"] == 2 and type(s["server_version_num"]) is int
            and s["server_version_num"] == identity["version"] and type(s["database_oid"]) is int
            and s["database_oid"] == identity["db_oid"] and s["postmaster_epoch"] == epoch,
            "Sample source changed")
    require(clock(s["stats_snapshot_at"]) <= clock(s["captured_at"]), "Invalid snapshot clock")
    clock(s["postmaster_start"])
    require(numeric_count(s["observer_pid"]) and s["observer_pid"] > 0, "Invalid observer PID")
    require(type(s["activity_capped"]) is bool and isinstance(s["activity"],list)
            and len(s["activity"]) <= 50, "Invalid activity scope")
    seen = set()
    for row in s["activity"]:
        require(numeric_count(row["pid"]) and row["pid"] > 0 and row["pid"] not in seen
                and row["pid"] != s["observer_pid"], "Invalid activity PID")
        seen.add(row["pid"])
        # Null state/start is possible with missing visibility, not proof of inactivity.
        if row["backend_start"] is not None:
            clock(row["backend_start"])
        if row["state"] != "active":
            require(row["active_query_age_seconds"] is None, "Idle session has active-query age")
    require(isinstance(s["lock_edges"],list) and len(s["lock_edges"]) <= 1, "Ambiguous fixture lock edge")
    for edge in s["lock_edges"]:
        require(numeric_count(edge["waiter_pid"]) and edge["waiter_pid"] > 0
                and numeric_count(edge["holder_pid"]) and edge["holder_pid"] > 0
                and edge["waiter_pid"] != edge["holder_pid"], "Invalid lock pair")
        clock(edge["waiter_start"]); clock(edge["holder_start"])
    check_row(s["database_stats"],DB_COUNTS)
    check_row(s["checkpointer"],CHECK_COUNTS)
    check_row(s["wal"],WAL_COUNTS)
    require(isinstance(s["io"],list) and 0 < len(s["io"]) <= 128, "Invalid I/O rows")
    keys=set()
    for row in s["io"]:
        k=io_key(row)
        require(k not in keys,"Duplicate I/O key")
        keys.add(k)
        check_row(row,IO_COUNTS)
    for row in [s["database_stats"],s["checkpointer"],s["wal"],*s["io"]]:
        require(row["stats_reset"] is None or clock(row["stats_reset"]) <= clock(s["stats_snapshot_at"]),
                "Reset epoch is newer than cumulative snapshot")


def counter_delta(rows, fields, seconds):
    """Reject missing rows, unknown/changed reset epochs and decreasing counters."""
    if any(row is None for row in rows):
        return {"status":"missing_row"}
    resets=[row["stats_reset"] for row in rows]
    if any(v is None for v in resets):
        return {"status":"unknown_reset"}
    if len(set(resets)) != 1:
        return {"status":"reset_changed"}
    result={}
    for field in fields:
        values=[row[field] for row in rows]
        if any(v is None for v in values):
            result[field]={"status":"unavailable"}
        elif any(b<a for a,b in zip(values,values[1:])):
            result[field]={"status":"counter_decreased"}
        else:
            delta=values[-1]-values[0]
            result[field]={"status":"comparable","delta":delta,"per_second":delta/seconds}
    return {"status":"evaluated","fields":result}


def summarize(samples, identity, epoch, tag, phase):
    require(len(samples)==10,"Incomplete window")
    for sample in samples:
        validate_sample(sample,identity,epoch)
    clocks=[clock(s["stats_snapshot_at"]) for s in samples]
    captured=[clock(s["captured_at"]) for s in samples]
    require(all(b>a for a,b in zip(clocks,clocks[1:])) and all(b>a for a,b in zip(captured,captured[1:])),
            "Non-increasing sampling clocks")
    seconds=(clocks[-1]-clocks[0]).total_seconds()
    maps=[{io_key(r):r for r in s["io"]} for s in samples]
    keys=sorted(set().union(*(set(m) for m in maps)))
    observed=[]
    for i,s in enumerate(samples,1):
        for r in s["activity"]:
            if r["application_name"] in {tag+"-"+suffix for suffix in (phase,"holder","waiter")}:
                observed.append({"sample":i,"pid":r["pid"],"backend_start":r["backend_start"],
                                 "state":r["state"],"wait_event_type":r["wait_event_type"],"wait_event":r["wait_event"]})
    return {"schema_version":2,"cumulative_elapsed_seconds":seconds,
            "activity_capped_samples":sum(s["activity_capped"] for s in samples),
            "fixture_activity":observed,"lock_edges":[{"sample":i,**e} for i,s in enumerate(samples,1) for e in s["lock_edges"]],
            "database":counter_delta([s["database_stats"] for s in samples],DB_COUNTS,seconds),
            "checkpointer":counter_delta([s["checkpointer"] for s in samples],CHECK_COUNTS,seconds),
            "wal":counter_delta([s["wal"] for s in samples],WAL_COUNTS,seconds),
            "io":[{"key":k,**counter_delta([m.get(k) for m in maps],IO_COUNTS,seconds)} for k in keys],
            "timing_rates":"not_calculated_workload_timing_policy_not_verified",
            "scope":"database and cluster background work included; activity samples are not wait durations"}


def workload_result(raw, phase):
    if phase=="sleep":
        require(not raw.strip(),"Unexpected sleep output")
        return {"completed":True}
    if phase=="cpu":
        require(raw.strip()=="64000000","Unexpected workload checksum")
        return {"checksum":64000000}
    require(phase in ("spill-low","spill-high"),"Unexpected workload")
    summary=S["parse"](raw.encode())
    root=summary["nodes"][0]
    require(summary["execution_time_ms"] is not None and root["actual_loops"]==1
            and root["actual_rows_per_loop"]==30000 and bool(root["buffers_as_reported_inclusive"]),
            "Unexpected sort plan cardinality or missing buffer evidence")
    require(all(n["actual_loops"] is not None and n["actual_startup_time_ms_per_loop"] is None
                and n["actual_total_time_ms_per_loop"] is None for n in summary["nodes"]),
            "Unexpected node timing or missing actual observations")
    doc=json.loads(raw)
    nodes=[doc[0]["Plan"]]
    sorts=[]
    while nodes:
        node=nodes.pop()
        if node.get("Node Type")=="Sort":
            method=node.get("Sort Method")
            space=node.get("Sort Space Type")
            used=node.get("Sort Space Used")
            require(space in ("Disk","Memory") and numeric_count(used),"Invalid sort-space evidence")
            sorts.append({"method":method if method in ("quicksort","external merge","external sort","top-N heapsort") else "Other",
                          "space_type":space,"space_kb":used})
        nodes.extend(node.get("Plans",[]))
    require(bool(sorts),"No instrumented Sort node")
    return {"summary":summary,"sorts":sorts}


@contextmanager
def exclusive(directory):
    H["owned"](directory,directory=True,mode=0o700)
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


class Lab:
    def __init__(self,root):
        self.root=root
        H["guard"](root); H["check_client"](root)
        self.start=H["admin_start"](root)
        self.identity=json.loads(H["admin_value"](root,IDENTITY,self.start))
        require(type(self.identity["db_oid"]) is int and 180000<=self.identity["version"]<190000,"Wrong source")
        self.directory=root/"evidence-029"
        self.out=self.directory
        self.tag=None
        self.catalog=None
        self.monitor_only=False

    def save(self,name,raw):
        H["private_write"](self.out/name,raw)

    def write(self,name,value):
        self.save(name,encode(value))

    def snapshot_catalog(self):
        return json.loads(H["admin_value"](self.root,"coalesce("+CATALOG+",'null'::jsonb)",self.start))

    def gate(self,role):
        conditions=[H["predicate"](self.root,role,start=self.start),
          f"extract(epoch FROM pg_postmaster_start_time())::text='{self.start}'",
          IDENTITY+"="+literal(json.dumps(self.identity))+"::jsonb"]
        if not self.monitor_only:
            conditions.append("coalesce("+CATALOG+",'null'::jsonb)="+literal(json.dumps(self.catalog))+"::jsonb")
        return "SELECT 1 / CASE WHEN ("+") AND (".join(conditions)+") THEN 1 ELSE 0 END;"

    def capture(self,name,role,actor,*,sql=None,file=None,variables=None,deadline=20,guard_lines=1):
        require(not self.monitor_only or (role=="lab_observer" and file=="029-resource-snapshot.sql" and sql is None),
                "External observation permits only fixed read-only snapshot")
        self.write(name+"-attempt.json",{"source":self.identity,"start":self.start,"tag":self.tag,
                   "role":role,"actor":actor,"script":file,"variables":variables,"at":stamp()})
        env=H["env_for"](self.root/"credentials.pgpass")
        env["PGAPPNAME"]=self.tag+"-"+actor
        env["PGOPTIONS"]+=(" -c statement_timeout=13s -c transaction_timeout=17s -c lock_timeout=500ms"
                           " -c standard_conforming_strings=on -c idle_in_transaction_session_timeout=5s"
                           " -c client_min_messages=warning -c timezone=UTC")
        args=H["args_for"](self.root,role)+["-c",self.gate(role)]
        for k,v in (variables or {}).items():
            args+=["-v",k+"="+str(v)]
        args+=["-f",str(HERE/file) if file else "-"]
        try:
            p=subprocess.run(args,input=sql,env=env,text=True,capture_output=True,timeout=deadline)
        except subprocess.TimeoutExpired as e:
            for suffix,raw in (("stdout",e.stdout),("stderr",e.stderr)):
                self.save(name+"."+suffix,raw.encode() if isinstance(raw,str) else raw or b"")
            self.write(name+"-result.json",{"execution":"client_timeout","at":stamp()})
            raise ValueError("Uncertain client timeout; no replay")
        output,error=p.stdout.encode(),p.stderr.encode()
        self.save(name+".stdout",output); self.save(name+".stderr",error)
        self.write(name+"-result.json",{"exit_code":p.returncode,"at":stamp(),
           "stdout_sha256":hashlib.sha256(output).hexdigest(),"stderr_sha256":hashlib.sha256(error).hexdigest()})
        parts=p.stdout.split("\n",guard_lines)
        require(p.returncode==0 and not p.stderr.strip() and len(parts)==guard_lines+1
                and all(x.strip()=="1" for x in parts[:-1]),"Unverified SQL execution")
        return parts[-1]

    def setup(self):
        require(self.snapshot_catalog() is None,"Existing fixture")
        self.directory.mkdir(mode=0o700)
        self.tag="c029-"+secrets.token_hex(12)
        sql=f"""BEGIN;
CREATE SCHEMA c029_resources AUTHORIZATION lab_admin;
CREATE TABLE c029_resources.lock_probe(id integer PRIMARY KEY) USING heap;
INSERT INTO c029_resources.lock_probe VALUES (1);
GRANT USAGE ON SCHEMA c029_resources TO lab_app;
GRANT SELECT ON c029_resources.lock_probe TO lab_app;
COMMENT ON SCHEMA c029_resources IS '{self.tag}';
COMMENT ON TABLE c029_resources.lock_probe IS '{self.tag}';
COMMENT ON INDEX c029_resources.lock_probe_pkey IS '{self.tag}';
COMMIT;
"""
        with exclusive(self.directory):
            require(not self.capture("setup","lab_admin","setup",sql=sql).strip(),"Unexpected setup output")
            self.catalog=self.snapshot_catalog()
            validate_catalog(self.catalog,self.tag)
            self.write("fixture.json",{"source":self.identity,"start":self.start,"tag":self.tag,"catalog":self.catalog})

    def load(self):
        record=json.loads(H["read_owned"](self.directory/"fixture.json",limit=10_000_000))
        require(record["source"]==self.identity and record["start"]==self.start,"Stale fixture")
        self.tag,self.catalog=record["tag"],record["catalog"]
        validate_catalog(self.catalog,self.tag)
        require(self.snapshot_catalog()==self.catalog,"Fixture changed")
        require(not os.path.lexists(self.directory/"cleanup-attempt.json"),"Cleanup already attempted")

    def sample(self,i):
        name=f"sample-{i:02d}"
        raw=self.capture(name,"lab_observer","observer",file="029-resource-snapshot.sql",deadline=10,
                         variables={"tag":self.tag,"relation_oid":0 if self.monitor_only else self.catalog["relations"]["lock_probe"]["oid"]})
        data=json.loads(raw)
        validate_sample(data,self.identity,self.start)
        self.save(name+".json",raw.encode())
        return data

    def holder_state(self):
        oid=self.catalog["relations"]["lock_probe"]["oid"]
        expr=f"""coalesce((SELECT jsonb_agg(jsonb_build_array(a.pid,a.backend_start))
        FROM pg_stat_activity a WHERE a.datname='ops_lab' AND a.usename='lab_admin'
        AND a.application_name='{self.tag}-holder' AND a.wait_event_type='Timeout' AND a.wait_event='PgSleep'
        AND EXISTS(SELECT 1 FROM pg_locks l WHERE l.pid=a.pid AND l.database={self.identity['db_oid']}
        AND l.relation={oid} AND l.locktype='relation' AND l.mode='AccessExclusiveLock' AND l.granted)),'[]'::jsonb)"""
        return json.loads(H["admin_value"](self.root,expr,self.start))

    def holder(self):
        sql="BEGIN;\nLOCK TABLE c029_resources.lock_probe IN ACCESS EXCLUSIVE MODE NOWAIT;\n"+self.gate("lab_admin")+"\nSELECT pg_sleep(10);\nCOMMIT;\n"
        require(not self.capture("holder","lab_admin","holder",sql=sql,guard_lines=2).strip(),"Holder output unexpected")

    def waiter(self):
        sql="BEGIN READ ONLY;\nSET LOCAL statement_timeout='12s';\nSET LOCAL lock_timeout='11s';\nSELECT id FROM c029_resources.lock_probe;\nCOMMIT;\n"
        require(self.capture("waiter","lab_app","waiter",sql=sql).strip()=="1","Waiter result unexpected")

    def workload(self,phase):
        raw=self.capture("workload","lab_admin",phase,file="029-resource-workload.sql",
                         variables={"mode":phase.replace("-","_")})
        result=workload_result(raw,phase)
        if phase.startswith("spill-"):
            self.save("workload-plan.json",raw.encode())
        self.write("workload-verified.json",result)

    def host_command(self,name,args):
        start=stamp()
        path=shutil.which(args[0])
        if path is None:
            self.write(name+"-status.json",{"status":"unavailable","start":start,"end":stamp()})
            return
        try:
            p=subprocess.run([path,*args[1:]],env={"PATH":os.environ["PATH"],"LC_ALL":"C"},
                             capture_output=True,timeout=15)
            self.save(name+".stdout",p.stdout); self.save(name+".stderr",p.stderr)
            self.write(name+"-status.json",{"status":"completed" if p.returncode==0 else "failed",
                       "exit_code":p.returncode,"start":start,"end":stamp()})
        except subprocess.TimeoutExpired as e:
            self.save(name+".stdout",e.stdout or b""); self.save(name+".stderr",e.stderr or b"")
            self.write(name+"-status.json",{"status":"timeout","start":start,"end":stamp()})
        except OSError:
            self.write(name+"-status.json",{"status":"unavailable","start":start,"end":stamp()})

    def host_snapshot(self,label):
        values={"at":stamp(),"scope":"collector Linux host/namespace, not verified PostgreSQL cgroup",
                "kernel":os.uname().release,"os_reported_logical_cpus":os.cpu_count()}
        for name,path in [("meminfo","/proc/meminfo"),*[(f"psi-{r}",f"/proc/pressure/{r}") for r in ("cpu","memory","io")]]:
            try:
                with open(path,"rb") as f:
                    raw=f.read(65537)
                if len(raw)>65536:
                    raise ValueError("Oversized host file")
                self.save(label+"-"+name+".txt",raw); values[name]="collected"
            except (OSError,ValueError):
                values[name]="unavailable"
        self.write(label+"-host.json",values)

    def window(self,phase):
        if self.monitor_only:
            require(phase in EXTERNAL_PHASES,"Unknown external observation phase")
            self.out=Path(tempfile.mkdtemp(prefix=phase+".",dir=self.root))
        else:
            require(phase in PHASES,"Unknown fixture phase")
            self.out=self.directory/phase
            self.out.mkdir(mode=0o700)
        self.write("phase-attempt.json",{"phase":phase,"source":self.identity,"start":self.start,"tag":self.tag,"at":stamp()})
        print("Evidence: "+str(self.out),flush=True)
        self.host_snapshot("before")
        samples=[self.sample(1)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            host=[pool.submit(self.host_command,"vmstat",["vmstat","1","11"]),
                  pool.submit(self.host_command,"iostat",["iostat","-x","-y","1","10"])]
            work=[]
            holder=None
            if phase=="lock":
                work.append(pool.submit(self.holder))
                end=time.monotonic()+5
                while time.monotonic()<end:
                    ready=self.holder_state()
                    if len(ready)==1:
                        holder=ready[0]
                        break
                    require(not ready,"Ambiguous holder")
                    time.sleep(0.2)
                require(holder is not None,"Holder not verified")
                self.write("holder-ready.json",{"identity":holder,"at":stamp()})
                work.append(pool.submit(self.waiter))
            elif phase!="baseline" and not self.monitor_only:
                work.append(pool.submit(self.workload,phase))
            for i in range(2,10):
                time.sleep(1)
                samples.append(self.sample(i))
            for job in work:
                job.result()
            time.sleep(1)  # Allow fresh publication after known workload client exit; not a flush guarantee.
            samples.append(self.sample(10))
            for job in host:
                job.result()
        self.host_snapshot("after")
        report=summarize(samples,self.identity,self.start,self.tag,phase)
        if phase=="lock":
            # The snapshot clock and readiness query use the same server's timezone policy;
            # compare normalized timestamp values, not string spellings.
            report["verified_holder_edge_observed"]=any(e["holder_pid"]==holder[0] and
                clock(e["holder_start"])==clock(holder[1]) for e in report["lock_edges"])
        if phase=="sleep":
            report["sleep_observed"]=any(a["state"]=="active" and a["wait_event_type"]=="Timeout"
                and a["wait_event"]=="PgSleep" for a in report["fixture_activity"])
        if not self.monitor_only:
            require(self.snapshot_catalog()==self.catalog,"Fixture changed during window")
        self.write("window-summary.json",report)
        self.write("window-complete.json",{"phase":phase,"capture_complete":True,"at":stamp(),
                   "source":self.identity,"start":self.start,"tag":self.tag,
                   "note":"Collection complete, not proof of bottleneck or plan improvement"})
        self.save("collection-status.txt",b"Collection complete; inspect window-summary.json and scope limits.\n")

    def cleanup(self):
        active=H["admin_value"](self.root,f"(SELECT count(*) FROM pg_stat_activity WHERE datname='ops_lab' AND application_name LIKE '{self.tag}-%')",self.start)
        require(active=="0","Tagged actors still exist")
        sql="BEGIN;\nLOCK TABLE c029_resources.lock_probe IN ACCESS EXCLUSIVE MODE NOWAIT;\n"+self.gate("lab_admin")+"\nDROP TABLE c029_resources.lock_probe;\nDROP SCHEMA c029_resources;\nCOMMIT;\n"
        require(not self.capture("cleanup","lab_admin","cleanup",sql=sql,guard_lines=2).strip() and self.snapshot_catalog() is None,
                "Cleanup not confirmed")
        self.write("cleanup-verified.json",{"verified":True,"at":stamp(),"source":self.identity,"tag":self.tag})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("setup",*PHASES,"cleanup",*EXTERNAL_PHASES))
    action=parser.parse_args().action
    try:
        lab=Lab(Path(os.environ["PG_LAB_ROOT"]))
        if action=="setup":
            lab.setup()
        elif action in EXTERNAL_PHASES:
            lab.monitor_only=True
            lab.tag="c029-"+secrets.token_hex(12)
            lab.window(action)
        else:
            with exclusive(lab.directory):
                lab.load()
                if action=="cleanup":
                    lab.cleanup()
                else:
                    lab.window(action)
        print(action+": collection/operation completed; inspect private evidence.")
        return 0
    except (KeyError,TypeError,ValueError,OSError,OverflowError,RecursionError,subprocess.SubprocessError):
        print("Action not verified. Preserve private evidence; do not replay uncertain actions.",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
