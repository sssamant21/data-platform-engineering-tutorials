#!/usr/bin/env python3
"""Guarded Chapter 030 incident project; PostgreSQL 18 disposable primary only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import threading
import time

HERE=Path(__file__).resolve().parent
H=runpy.run_path(str(HERE/"012-hba-lab.py"))
R=runpy.run_path(str(HERE/"029-resource-lab.py"))
S=runpy.run_path(str(HERE/"027-plan-summary.py"))
P=runpy.run_path(str(HERE/"030-request-probe.py"))
require=R["require"]
clock=R["clock"]
stamp=R["stamp"]
encode=R["encode"]
literal=R["literal"]
PHASES=("setup","baseline","incident","recovered","after-stats","after-rollback","cleanup")
IDENTITY=R["IDENTITY"]
TRUTH={"rows":20000,"pairs":100,"compatible":200,"pattern":20000}
TRUTH_SQL="""SELECT jsonb_build_object('rows',count(*),'pairs',count(DISTINCT (a,b)),
 'compatible',count(*) FILTER (WHERE a=7 AND b=7),
 'pattern',count(*) FILTER (WHERE id BETWEEN 1 AND 20000 AND a=(id-1)%100 AND b=a))
 FROM c030_incident.requests;"""
CATALOG = """(SELECT jsonb_build_object(
 'schema',jsonb_build_object('oid',n.oid::bigint,'owner',pg_get_userbyid(n.nspowner),
                            'tag',obj_description(n.oid,'pg_namespace'),'acl',n.nspacl),
 'relations',(SELECT jsonb_object_agg(c.relname,jsonb_build_object(
   'oid',c.oid::bigint,'owner',pg_get_userbyid(c.relowner),'kind',c.relkind,
   'tag',obj_description(c.oid,'pg_class'),'am',c.relam::bigint,
   'persistence',c.relpersistence,'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,
   'acl',c.relacl,
   'columns',(SELECT jsonb_agg(jsonb_build_array(a.attnum,a.attname,a.atttypid::bigint,
        a.attnotnull,a.attisdropped,a.attgenerated,a.attidentity,d.adbin::text) ORDER BY a.attnum)
      FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
      WHERE a.attrelid=c.oid AND a.attnum>0),
   'index',(SELECT to_jsonb(i) FROM pg_index i WHERE i.indexrelid=c.oid),
   'triggers',(SELECT count(*) FROM pg_trigger t WHERE t.tgrelid=c.oid),
   'rules',(SELECT count(*) FROM pg_rewrite w WHERE w.ev_class=c.oid),
   'inheritance',(SELECT count(*) FROM pg_inherits i WHERE i.inhrelid=c.oid OR i.inhparent=c.oid)))
   FROM pg_class c WHERE c.relnamespace=n.oid),
 'targets',(SELECT jsonb_object_agg(a.attname,a.attstattarget)
   FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
   WHERE c.relnamespace=n.oid AND c.relname='requests' AND a.attnum>0 AND NOT a.attisdropped),
 'objects',coalesce((SELECT jsonb_agg(jsonb_build_object(
    'oid',e.oid::bigint,'name',e.stxname,'schema_oid',e.stxnamespace::bigint,
    'table_oid',e.stxrelid::bigint,'owner',pg_get_userbyid(e.stxowner),
    'tag',obj_description(e.oid,'pg_statistic_ext'),'keys',e.stxkeys::text,
    'kinds',e.stxkind,'target',e.stxstattarget,'has_expression',e.stxexprs IS NOT NULL)
    ORDER BY e.oid)
   FROM pg_statistic_ext e WHERE e.stxnamespace=n.oid OR e.stxrelid IN
       (SELECT c.oid FROM pg_class c WHERE c.relnamespace=n.oid)), '[]'::jsonb))
 FROM pg_namespace n WHERE n.nspname='c030_incident')"""


def validate_catalog(cat,tag,with_stats):
    require(isinstance(cat,dict) and re.fullmatch(r"c030-[0-9a-f]{24}",tag),"Invalid fixture")
    schema=cat["schema"]
    require(type(schema["oid"]) is int and schema["oid"]>0 and schema["owner"]=="lab_admin"
            and schema["tag"]==tag,"Unexpected schema identity")
    rels=cat["relations"]
    require(set(rels)=={"requests","requests_pkey"},"Unexpected object set")
    for name,kind in (("requests","r"),("requests_pkey","i")):
        obj=rels[name]
        require(type(obj["oid"]) is int and obj["oid"]>0 and obj["kind"]==kind
                and obj["owner"]=="lab_admin" and obj["tag"]==tag and obj["persistence"]=="p"
                and not obj["rls"] and not obj["force_rls"]
                and not any(obj[k] for k in ("triggers","rules","inheritance")),"Unexpected fixture object")
    require(cat["targets"]=={"id":None,"a":None,"b":None},"Unexpected column targets")
    objects=cat["objects"]
    if with_stats:
        require(len(objects)==1,"Expected exactly one statistics object")
        obj=objects[0]
        require(type(obj["oid"]) is int and obj["oid"]>0 and obj["name"]=="request_ab_dependencies"
                and obj["schema_oid"]==schema["oid"] and obj["table_oid"]==rels["requests"]["oid"]
                and obj["owner"]=="lab_admin" and obj["tag"]==tag and obj["keys"]=="2 3"
                and obj["kinds"]==["f"] and obj["target"] is None and not obj["has_expression"],
                "Unexpected statistics definition")
    else:
        require(objects==[],"Statistics object present before experiment or after rollback")


def checked_plan(raw):
    summary=S["parse"](raw.encode())
    root=summary["nodes"][0]
    require(summary["execution_time_ms"] is not None and root["actual_loops"]==1
            and root["actual_rows_per_loop"]==1 and bool(root["buffers_as_reported_inclusive"]),
            "Missing execution or wrong aggregate result count")
    require(all(n["actual_loops"] is not None and n["actual_startup_time_ms_per_loop"] is None
                and n["actual_total_time_ms_per_loop"] is None for n in summary["nodes"]),
            "Unexpected timing or missing actual observations")
    nodes=[(json.loads(raw)[0]["Plan"],"0")]
    matches=[]
    while nodes:
        node,path=nodes.pop()
        if node.get("Relation Name")=="requests" and node.get("Schema")=="c030_incident":
            matches.append(path)
        nodes.extend((n,path+"."+str(i)) for i,n in enumerate(node.get("Plans",[])))
    require(len(matches)==1,"Expected one fixture relation scan")
    scan=next(n for n in summary["nodes"] if n["path"]==matches[0])
    require(scan["actual_loops"]==1 and scan["actual_rows_per_loop"]==200
            and scan["estimated_rows_per_invocation"] is not None,"Wrong scan cardinality")
    estimate=scan["estimated_rows_per_invocation"]
    return summary,{"estimated_rows":estimate,"actual_rows":200,"node_type":scan["node_type"],
                    "q_error":max(estimate/200,200/estimate) if estimate>0 else None,
                    "execution_time_ms":summary["execution_time_ms"]}


class ResourceWindow(R["Lab"]):
    """Reuse the read-only Chapter 029 collector with explicit phase barriers."""
    def __init__(self,root,first,done,identity,start):
        super().__init__(root)
        require(self.identity==identity and self.start==start,"Resource observer source changed")
        self.monitor_only=True
        self.tag="c029-"+secrets.token_hex(12)
        self.first,self.done=first,done

    def sample(self,i):
        if i==10:
            require(self.done.wait(80),"Workload completion barrier expired")
        result=super().sample(i)
        if i==1:
            self.first.set()
        return result

    def collect(self,phase):
        self.window("c030-"+phase)
        return str(self.out)


class Lab:
    def __init__(self,root):
        self.root=root
        H["guard"](root);H["check_client"](root)
        self.start=H["admin_start"](root)
        self.identity=json.loads(H["admin_value"](root,IDENTITY,self.start))
        require(type(self.identity["db_oid"]) is int and 180000<=self.identity["version"]<190000,
                "Wrong source")
        self.directory=root/"evidence-030"
        self.out=self.directory
        self.tag=None
        self.catalog=None

    def save(self,name,raw):
        H["private_write"](self.out/name,raw)

    def write(self,name,value):
        self.save(name,encode(value))

    def read(self,name):
        return json.loads(H["read_owned"](self.directory/name,limit=10_000_000))

    def snapshot(self):
        return json.loads(H["admin_value"](self.root,"coalesce("+CATALOG+",'null'::jsonb)",self.start))

    def gate(self,role):
        conditions=[H["predicate"](self.root,role,start=self.start),
          f"extract(epoch FROM pg_postmaster_start_time())::text='{self.start}'",
          IDENTITY+"="+literal(json.dumps(self.identity))+"::jsonb",
          "coalesce("+CATALOG+",'null'::jsonb)="+literal(json.dumps(self.catalog))+"::jsonb"]
        return "SELECT 1 / CASE WHEN ("+") AND (".join(conditions)+") THEN 1 ELSE 0 END;"

    def execute(self,name,role,actor,*,sql=None,file=None,variables=None,deadline=10):
        application=self.tag+"-"+actor
        self.write(name+"-attempt.json",{"source":self.identity,"start":self.start,"tag":self.tag,
                   "role":role,"application_name":application,"script":file,"variables":variables,"at":stamp()})
        env=H["env_for"](self.root/"credentials.pgpass")
        env["PGAPPNAME"]=application
        env["PGOPTIONS"]+=(" -c statement_timeout=15s -c lock_timeout=500ms -c transaction_timeout=27s"
          " -c idle_in_transaction_session_timeout=5s -c standard_conforming_strings=on"
          " -c timezone=UTC -c default_statistics_target=100 -c client_min_messages=warning")
        args=H["args_for"](self.root,role)+["-c",self.gate(role)]
        for k,v in (variables or {}).items():
            args+=["-v",k+"="+str(v)]
        args+=["-f",str(HERE/file) if file else "-"]
        started=stamp();tick=time.monotonic()
        try:
            p=subprocess.run(args,input=sql,env=env,text=True,capture_output=True,timeout=deadline)
            output,error=p.stdout.encode(),p.stderr.encode()
            status=p.returncode;timeout=False
        except subprocess.TimeoutExpired as e:
            output=e.stdout.encode() if isinstance(e.stdout,str) else e.stdout or b""
            error=e.stderr.encode() if isinstance(e.stderr,str) else e.stderr or b""
            status=None;timeout=True
        timing={"client_started_at":started,"client_ended_at":stamp(),
                "duration_ms":round((time.monotonic()-tick)*1000,3)}
        self.save(name+".stdout",output);self.save(name+".stderr",error)
        self.write(name+"-result.json",{**timing,"exit_code":status,"client_timeout":timeout,
            "stdout_sha256":hashlib.sha256(output).hexdigest(),"stderr_sha256":hashlib.sha256(error).hexdigest()})
        return output.decode(errors="replace"),error.decode(errors="replace"),status,timeout,timing

    def capture(self,name,role,actor,*,guard_lines=1,**kwargs):
        out,err,status,timeout,_=self.execute(name,role,actor,**kwargs)
        parts=out.split("\n",guard_lines)
        require(not timeout and status==0 and not err.strip() and len(parts)==guard_lines+1
                and all(x.strip()=="1" for x in parts[:-1]),"SQL capture not confirmed")
        return parts[-1]

    def receipt(self,phase,**extra):
        record={"phase":phase,"validated":True,"source":self.identity,
            "start":self.start,"tag":self.tag,"catalog":self.catalog,"at":stamp(),**extra}
        if phase=="after-rollback":
            evidence={p:self.read(p+"-verified.json") for p in PHASES[1:-2]}
            evidence[phase]=record
            self.write("machine-evidence-summary.json",evidence)
        self.write(phase+"-verified.json",record)

    def setup(self):
        require(self.snapshot() is None,"Existing fixture")
        self.directory.mkdir(mode=0o700)
        self.tag="c030-"+secrets.token_hex(12)
        with R["exclusive"](self.directory):
            require(not self.capture("setup","lab_admin","setup",file="030-project-setup.sql",
                                    variables={"tag":self.tag},deadline=25).strip(),"Setup output")
            self.catalog=self.snapshot()
            validate_catalog(self.catalog,self.tag,False)
            self.truth("setup-truth")
            self.save("report.md",(HERE.parent/"templates"/"030-slowness-investigation-report.md").read_bytes())
            self.receipt("setup")

    def previous(self,phase):
        prior=PHASES[PHASES.index(phase)-1]
        rec=self.read(prior+"-verified.json")
        require(rec["phase"]==prior and rec["validated"] is True
                and rec["source"]==self.identity and rec["start"]==self.start,"Prior phase stale or incomplete")
        self.tag,self.catalog=rec["tag"],rec["catalog"]
        validate_catalog(self.catalog,self.tag,prior=="after-stats")
        require(self.snapshot()==self.catalog,"Fixture metadata changed")
        require(not os.path.lexists(self.directory/"cleanup-attempt.json"),"Cleanup already attempted")

    def truth(self,name):
        value=json.loads(self.capture(name,"lab_admin","truth",sql=TRUTH_SQL))
        require(value==TRUTH,"Unexpected fixture truth")
        self.write(name+".json",value)

    def request_phase(self,phase):
        records=[]
        for i in range(1,9):
            actor=f"probe-{phase}-{i:02d}"
            out,err,status,timeout,timing=self.execute(f"request-{i:02d}","lab_app",actor,
                                                      sql=P["REQUEST_SQL"],deadline=6)
            parsed=P["classify"](out,err,status,self.tag+"-"+actor,timeout)
            record={"phase":phase,"attempt":i,**timing,**parsed}
            self.write(f"request-{i:02d}.json",record)
            records.append(record)
            require(parsed["outcome"]!="guard_or_preamble_failed","Guard or request preamble failed")
            if i!=8:
                time.sleep(0.2)
        self.save("requests.jsonl",b"".join((json.dumps(r,allow_nan=False)+"\n").encode() for r in records))
        return records

    def plan(self):
        raw=self.capture("plan","lab_app","plan",file="030-project-plan.sql")
        summary,comparison=checked_plan(raw)
        self.save("plan.json",raw.encode());self.write("plan-summary.json",summary)
        self.write("plan-comparison.json",comparison)
        return comparison

    def relation_oid(self):
        return self.catalog["relations"]["requests"]["oid"]

    def active_actors(self):
        return H["admin_value"](self.root,
          f"(SELECT count(*) FROM pg_stat_activity WHERE datname='ops_lab' AND application_name LIKE '{self.tag}-%')",
          self.start)

    def holder_state(self):
        expr=f"""coalesce((SELECT jsonb_agg(jsonb_build_object('pid',a.pid,'backend_start',a.backend_start))
        FROM pg_stat_activity a WHERE a.datname='ops_lab' AND a.usename='lab_admin'
        AND a.application_name='{self.tag}-holder' AND a.state='active'
        AND a.wait_event_type='Timeout' AND a.wait_event='PgSleep'
        AND EXISTS(SELECT 1 FROM pg_locks l WHERE l.pid=a.pid AND l.database={self.identity['db_oid']}
        AND l.relation={self.relation_oid()} AND l.locktype='relation'
        AND l.mode='AccessExclusiveLock' AND l.granted)),'[]'::jsonb)"""
        return json.loads(H["admin_value"](self.root,expr,self.start))

    def holder(self):
        sql=("BEGIN;\nSET LOCAL statement_timeout='20s';\nSET LOCAL lock_timeout='1s';\n"
             "LOCK TABLE c030_incident.requests IN ACCESS EXCLUSIVE MODE NOWAIT;\n"
             +self.gate("lab_admin")+"\nSELECT pg_sleep(18);\nROLLBACK;\n")
        require(not self.capture("holder","lab_admin","holder",sql=sql,deadline=30,guard_lines=2).strip(),
                "Unconfirmed holder output")

    def observe(self,i):
        name=f"observer-{i:02d}"
        start=stamp()
        raw=self.capture(name,"lab_observer","observer",file="030-project-observer.sql",
            variables={"tag":self.tag,"relation_oid":self.relation_oid()},deadline=6)
        end=stamp()
        edges=json.loads(raw)
        require(isinstance(edges,list) and len(edges)<=1,"Ambiguous bounded lock edge")
        obs={"sample":i,"client_started_at":start,"client_ended_at":end,"edges":edges}
        self.write(name+".json",obs)
        return obs

    def with_resource(self,phase):
        first,done=threading.Event(),threading.Event()
        resource=ResourceWindow(self.root,first,done,self.identity,self.start)
        holder=None;observations=[];matches=[]
        with ThreadPoolExecutor(max_workers=3) as pool:
            window=pool.submit(resource.collect,phase)
            try:
                require(first.wait(15),"First resource sample unavailable")
                if phase=="incident":
                    held=pool.submit(self.holder)
                    deadline=time.monotonic()+5
                    while time.monotonic()<deadline:
                        ready=self.holder_state()
                        if len(ready)==1:
                            holder=ready[0];break
                        require(not ready,"Ambiguous holder")
                        time.sleep(0.15)
                    require(holder is not None,"Holder not verified")
                    self.write("holder-ready.json",{"holder":holder,"at":stamp(),"relation_oid":self.relation_oid()})
                    probe=pool.submit(self.request_phase,phase)
                    end=time.monotonic()+18
                    for i in range(1,41):
                        if probe.done() or time.monotonic()>=end:
                            break
                        observations.append(self.observe(i))
                        time.sleep(0.1)
                    records=probe.result()
                    held.result()  # Known holder rolls back in its own session.
                    matches=P["matched_edges"](records,observations,holder,self.relation_oid())
                    self.write("matched-edges.json",matches)
                else:
                    records=self.request_phase(phase)
            finally:
                done.set()
            path=window.result()
        self.write("resource-window.json",{"path":path,"scope":"independent Chapter 029 observer; first/final samples bracket known workload clients"})
        return records,matches

    def maintenance(self,phase):
        sql=("BEGIN;\nSET LOCAL statement_timeout='15s';\nSET LOCAL lock_timeout='1s';\n"
             "LOCK TABLE c030_incident.requests IN SHARE UPDATE EXCLUSIVE MODE NOWAIT;\n"+self.gate("lab_admin")+"\n")
        if phase=="after-stats":
            sql+=("CREATE STATISTICS c030_incident.request_ab_dependencies (dependencies) ON a,b FROM c030_incident.requests;\n"
                  f"COMMENT ON STATISTICS c030_incident.request_ab_dependencies IS '{self.tag}';\n"
                  "SET LOCAL default_statistics_target=100;\nANALYZE c030_incident.requests;\n")
        else:
            sql+="DROP STATISTICS c030_incident.request_ab_dependencies;\n"
        require(not self.capture("maintenance","lab_admin","maintenance",sql=sql+"COMMIT;\n",
                                  deadline=25,guard_lines=2).strip(),"Maintenance not verified")
        new=self.snapshot()
        validate_catalog(new,self.tag,phase=="after-stats")
        require(all(new[k]==self.catalog[k] for k in ("schema","relations","targets")),"Base fixture changed")
        self.catalog=new
        if phase=="after-stats":
            raw=self.capture("statistics-inventory","lab_admin","inventory",sql="""SELECT jsonb_build_object(
              'name',statistics_name,'owner',statistics_owner,'columns',attnames,'kinds',kinds,
              'dependencies_present',dependencies IS NOT NULL)
              FROM pg_stats_ext WHERE schemaname='c030_incident' AND tablename='requests'
              AND statistics_schemaname='c030_incident' AND NOT inherited;""")
            data=json.loads(raw)
            require(data=={"name":"request_ab_dependencies","owner":"lab_admin","columns":["a","b"],
                           "kinds":["f"],"dependencies_present":True},"Dependencies data missing")
            self.write("statistics-inventory.json",data)

    def phase(self,phase):
        self.previous(phase)
        if phase=="cleanup":
            self.cleanup();return
        require(self.active_actors()=="0","Prior tagged sessions remain")
        self.out=self.directory/phase
        self.out.mkdir(mode=0o700)
        self.write("phase-attempt.json",{"phase":phase,"source":self.identity,"start":self.start,"tag":self.tag,"at":stamp()})
        if phase in ("after-stats","after-rollback"):
            self.maintenance(phase)
            records=self.request_phase(phase);matches=[]
        else:
            records,matches=self.with_resource(phase)
        results=P["summarize"](records,phase)
        self.write("request-summary.json",results)
        require(results["acceptable_outcomes"],"Request outcome acceptance failed")
        if phase=="incident":
            require(bool(matches),"No exact failed-request/holder edge observed")
        require(self.active_actors()=="0","Tagged actors remain after phase")
        validate_catalog(self.catalog,self.tag,phase=="after-stats")
        require(self.snapshot()==self.catalog,"Fixture changed during phase")
        self.truth("truth")
        comparison=None if phase=="incident" else self.plan()
        self.out=self.directory
        self.receipt(phase,requests=results,matched_edges=len(matches),plan=comparison)

    def cleanup(self):
        require(self.active_actors()=="0","Tagged actors remain")
        sql=("BEGIN;\nLOCK TABLE c030_incident.requests IN ACCESS EXCLUSIVE MODE NOWAIT;\n"
             +self.gate("lab_admin")+"\nDROP TABLE c030_incident.requests;\nDROP SCHEMA c030_incident;\nCOMMIT;\n")
        require(not self.capture("cleanup","lab_admin","cleanup",sql=sql,guard_lines=2).strip()
                and self.snapshot() is None,"Cleanup not confirmed")
        self.catalog=None
        self.receipt("cleanup")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=PHASES)
    phase=parser.parse_args().phase
    try:
        lab=Lab(Path(os.environ["PG_LAB_ROOT"]))
        if phase=="setup":
            lab.setup()
        else:
            with R["exclusive"](lab.directory):
                lab.phase(phase)
        print(phase+": verified; inspect private evidence and complete the human report.")
        return 0
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError,subprocess.SubprocessError):
        print("Phase not verified. Retain evidence and investigate; do not replay uncertain operations.",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
