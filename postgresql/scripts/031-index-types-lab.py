#!/usr/bin/env python3
"""Isolated Chapter 031 experiment; preserve evidence, fail closed, never replay."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
IDENTITY = """jsonb_build_object('db_oid',(SELECT oid::bigint FROM pg_database
 WHERE datname=current_database()),'version',current_setting('server_version_num')::int)"""
CATALOG = """(SELECT jsonb_build_object(
 'oid',n.oid::bigint,'owner',pg_get_userbyid(n.nspowner),
 'tag',obj_description(n.oid,'pg_namespace'),'acl',n.nspacl,
 'extended_count',(SELECT count(*) FROM pg_statistic_ext e WHERE e.stxnamespace=n.oid
  OR e.stxrelid IN (SELECT c.oid FROM pg_class c WHERE c.relnamespace=n.oid)),
 'relations',(SELECT jsonb_object_agg(c.relname,jsonb_build_object(
  'oid',c.oid::bigint,'kind',c.relkind,'owner',pg_get_userbyid(c.relowner),
  'tag',obj_description(c.oid,'pg_class'),'persistence',c.relpersistence,
  'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,'acl',c.relacl,
  'method',(SELECT amname FROM pg_am WHERE oid=c.relam),'options',c.reloptions,
  'columns',(SELECT jsonb_agg(jsonb_build_array(a.attnum,a.attname,a.atttypid::bigint,
   a.attnotnull,a.attisdropped,a.attgenerated,a.attidentity,d.adbin::text) ORDER BY a.attnum)
   FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
   WHERE a.attrelid=c.oid AND a.attnum>0),
  'triggers',(SELECT count(*) FROM pg_trigger t WHERE t.tgrelid=c.oid),
  'rules',(SELECT count(*) FROM pg_rewrite r WHERE r.ev_class=c.oid),
  'inheritance',(SELECT count(*) FROM pg_inherits h WHERE h.inhrelid=c.oid OR h.inhparent=c.oid),
  'index',(SELECT jsonb_build_object('table_oid',i.indrelid::bigint,
   'primary',i.indisprimary,'unique',i.indisunique,'valid',i.indisvalid,
   'ready',i.indisready,'live',i.indislive,'keys',i.indkey::text,
   'nkeys',i.indnkeyatts,'natts',i.indnatts,'expressions',i.indexprs IS NOT NULL,
   'predicate',i.indpred IS NOT NULL,
   'classes',(SELECT jsonb_agg(jsonb_build_array(op.opcname,ns.nspname) ORDER BY u.ord)
    FROM unnest(i.indclass::oid[]) WITH ORDINALITY AS u(opclass_oid,ord)
    JOIN pg_opclass op ON op.oid=u.opclass_oid JOIN pg_namespace ns ON ns.oid=op.opcnamespace))
   FROM pg_index i WHERE i.indexrelid=c.oid)))
  FROM pg_class c WHERE c.relnamespace=n.oid))
 FROM pg_namespace n WHERE n.nspname='c031_indexes')"""
# Fixed definitions: method, column, table attribute number, operator class.
DEFS = {
    "events_pkey": ("btree", "id", "1", "int4_ops"),
    "event_key_btree": ("btree", "event_key", "2", "int4_ops"),
    "event_key_hash": ("hash", "event_key", "2", "int4_ops"),
    "tags_gin": ("gin", "tags", "5", "array_ops"),
    "span_gist": ("gist", "span", "6", "range_ops"),
    "location_spgist": ("spgist", "location", "7", "quad_point_ops"),
    "ordered_brin": ("brin", "ordered_at", "3", "timestamp_minmax_ops"),
    "scattered_brin": ("brin", "scattered_at", "4", "timestamp_minmax_ops"),
}
PK = {"events_pkey"}
SPECIAL = {"tags_gin", "span_gist", "location_spgist"}
BRIN = {"ordered_brin", "scattered_brin"}
EXPECTED = {"setup": PK, "baseline": PK, "btree": PK | {"event_key_btree"},
            "hash": PK | {"event_key_hash"}, "specialized": PK | SPECIAL,
            "brin": PK | SPECIAL | BRIN, "diagnostic": PK | SPECIAL | BRIN}
ROWS = {"eq": 5, "range": 250, "tags": 50, "span": 10, "points": 9,
        "ordered": 100, "scattered": 100}
SHAPES = {"setup": (), "baseline": tuple(ROWS), "btree": ("eq", "range"),
          "hash": ("eq", "range"), "specialized": ("tags", "span", "points"),
          "brin": ("ordered", "scattered"), "diagnostic": ("scattered",)}
PRIOR = {"baseline": "setup", "btree": "baseline", "hash": "btree",
         "specialized": "hash", "brin": "specialized", "diagnostic": "brin",
         "cleanup": "brin"}
TRUTH = """SELECT jsonb_build_object('total',count(*),
 'fixture',count(*) FILTER (WHERE id BETWEEN 1 AND 50000 AND event_key=id%10000
  AND ordered_at=timestamp '2026-01-01'+id*interval '1 second'
  AND scattered_at=timestamp '2026-01-01'+((id*7919)%50000)*interval '1 second'
  AND tags=ARRAY['common',CASE WHEN id%1000=0 THEN 'rare' ELSE 'normal' END]
  AND span=int4range(id,id+10,'[)') AND location ~= point(id%100,id/100)
  AND payload=repeat(md5(id::text),4)),
 'eq',count(*) FILTER(WHERE event_key=42),
 'range',count(*) FILTER(WHERE event_key>=42 AND event_key<92),
 'tags',count(*) FILTER(WHERE tags @> ARRAY['rare']::text[]),
 'span',count(*) FILTER(WHERE span @> 4242),
 'points',count(*) FILTER(WHERE location <@ box(point(10,10),point(12,12))),
 'ordered',count(*) FILTER(WHERE ordered_at>=timestamp '2026-01-01 01:00:00'
   AND ordered_at<timestamp '2026-01-01 01:01:40'),
 'scattered',count(*) FILTER(WHERE scattered_at>=timestamp '2026-01-01 01:00:00'
   AND scattered_at<timestamp '2026-01-01 01:01:40'))
 FROM c031_indexes.events;"""
# Built-in type OIDs in PostgreSQL 18 (int4, timestamp, text[], int4range, point, text).
COLUMNS = [("id",23),("event_key",23),("ordered_at",1114),("scattered_at",1114),
           ("tags",1009),("span",3904),("location",600),("payload",25)]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def validate_catalog(cat, tag, phase):
    require(isinstance(cat, dict) and re.fullmatch(r"c031-[0-9a-f]{24}", tag)
            and cat["owner"] == "lab_admin" and cat["tag"] == tag
            and type(cat["oid"]) is int and cat["oid"] > 0 and cat["extended_count"] == 0,
            "Unexpected schema")
    rels = cat["relations"]
    names = EXPECTED[phase]
    require(set(rels) == names | {"events"}, "Unexpected relation set")
    ids = set()
    for name, rel in rels.items():
        require(type(rel["oid"]) is int and rel["oid"] > 0 and rel["oid"] not in ids
                and rel["tag"] == tag and rel["owner"] == "lab_admin"
                and rel["persistence"] == "p" and not rel["rls"] and not rel["force_rls"]
                and all(rel[k] == 0 for k in ("triggers","rules","inheritance")),
                "Unexpected or changed relation")
        ids.add(rel["oid"])
        if name == "events":
            require(rel["kind"] == "r" and rel["method"] == "heap" and rel["index"] is None
                    and rel["columns"] == [[j,n,t,True,False,"","",None]
                     for j,(n,t) in enumerate(COLUMNS,1)], "Unexpected table definition")
            continue
        method, _, key, op = DEFS[name]
        idx = rel["index"]
        primary = name == "events_pkey"
        require(rel["kind"] == "i" and rel["method"] == method
                and idx == {"table_oid": rels["events"]["oid"],"primary":primary,
                            "unique":primary,"valid":True,"ready":True,"live":True,
                            "keys":key,"nkeys":1,"natts":1,"expressions":False,
                            "predicate":False,"classes":[[op,"pg_catalog"]]}
                and set(rel["options"] or []) == ({"pages_per_range=16"} if name in BRIN else set()),
                "Unexpected index definition or state: " + name)


def validate_truth(value):
    require(value == {"total":50000,"fixture":50000,**ROWS}, "Fixture contents or truth counts changed")


def validate_inventory(inv, cat, phase):
    indexes = inv["indexes"]
    require(set(indexes) == EXPECTED[phase], "Inventory index set mismatch")
    for name, row in indexes.items():
        rel = cat["relations"][name]
        idx = rel["index"]
        require(row["oid"] == rel["oid"] and row["method"] == rel["method"]
                and all(row[k] == idx[k] for k in ("primary","unique","valid","ready","live"))
                and row["classes"] == [DEFS[name][3]] and row["options"] == rel["options"]
                and type(row["main_bytes"]) is int and row["main_bytes"] > 0,
                "Inventory mismatch: " + name)
    require(type(inv["heap_main_bytes"]) is int and inv["heap_main_bytes"] > 0
            and type(inv["all_index_bytes"]) is int
            and inv["all_index_bytes"] >= sum(r["main_bytes"] for r in indexes.values()),
            "Invalid size observation")
    cor = inv["correlation"]
    require(isinstance(cor, dict) and set(cor) == {"ordered_at","scattered_at"}
            and all(type(v) in (int,float) and math.isfinite(v) and -1 <= v <= 1
                    for v in cor.values()), "Missing/invalid correlation")


def plan_result(raw, shape, phase):
    summary = S["parse"](raw)
    top = json.loads(raw)[0]
    root = top["Plan"]
    require(root["Actual Loops"] == 1 and root["Actual Rows"] == ROWS[shape]
            and summary["execution_time_ms"] is not None
            and "Shared Hit Blocks" in root and "Shared Read Blocks" in root,
            "Missing actual row/buffer/timing evidence")
    details = []
    def walk(node, path):
        require("Actual Startup Time" not in node and "Actual Total Time" not in node,
                "Unexpected per-node timing")
        name = node.get("Index Name")
        require(name is None or name in EXPECTED[phase], "Unexpected index reference")
        entry = {"path":path,"index":name}
        for k in ("Rows Removed by Index Recheck","Rows Removed by Filter"):
            if k in node:
                entry[k] = S["number"](node[k], k)
        for k in ("Exact Heap Blocks","Lossy Heap Blocks","Heap Fetches","Index Searches"):
            if k in node:
                entry[k] = S["count"](node[k], k)
        details.append(entry)
        for j, child in enumerate(node.get("Plans",[])):
            walk(child, path+"."+str(j))
    walk(root,"0")
    return {"shape":shape,"mode":"discourage_seqscan" if phase=="diagnostic" else "default_paths",
            "expected_rows":ROWS[shape],"summary":summary,"index_and_recheck_details":details}


def transition(phase, tag, gate):
    before = EXPECTED[PRIOR[phase]]
    after = EXPECTED.get(phase, set())
    sql = ["BEGIN;","LOCK TABLE c031_indexes.events IN ACCESS EXCLUSIVE MODE NOWAIT;",gate]
    for name in sorted(before-after-PK):
        sql.append("DROP INDEX c031_indexes."+name+";")
    if phase == "cleanup":
        sql += ["DROP TABLE c031_indexes.events;","DROP SCHEMA c031_indexes;"]
    else:
        for name in sorted(after-before):
            method,col,_,op = DEFS[name]
            options = " WITH (pages_per_range=16)" if name in BRIN else ""
            sql += [f"CREATE INDEX {name} ON c031_indexes.events USING {method} ({col} pg_catalog.{op}){options};",
                    f"COMMENT ON INDEX c031_indexes.{name} IS {literal(tag)};"]
    return "\n".join(sql+["COMMIT;",""])


@contextmanager
def exclusive(directory):
    H["owned"](directory,directory=True,mode=0o700)
    fd = os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


class Lab:
    def __init__(self, root):
        self.root = root
        H["guard"](root)
        H["check_client"](root)
        self.start = H["admin_start"](root)
        self.identity = json.loads(H["admin_value"](root,IDENTITY,self.start))
        require(type(self.identity["db_oid"]) is int and 180000<=self.identity["version"]<190000,"Wrong source")
        self.directory = root/"evidence-031"
        self.tag = None
        self.catalog = None

    def snapshot(self):
        return json.loads(H["admin_value"](self.root,"coalesce("+CATALOG+",'null'::jsonb)",self.start))

    def gate(self, role):
        conditions = [H["predicate"](self.root,role,start=self.start),
            f"extract(epoch FROM pg_postmaster_start_time())::text='{self.start}'",
            IDENTITY+"="+literal(json.dumps(self.identity))+"::jsonb",
            "coalesce("+CATALOG+",'null'::jsonb)="+literal(json.dumps(self.catalog))+"::jsonb"]
        return "SELECT 1 / CASE WHEN ("+") AND (".join(conditions)+") THEN 1 ELSE 0 END;"

    def save(self, name, raw):
        H["private_write"](self.directory/name,raw)

    def write(self, name, value):
        self.save(name,encode(value))

    def capture(self, name, role, *, sql=None, file=None, variables=None, deadline=80, guard_lines=1):
        self.write(name+"-attempt.json",{"source":self.identity,"start":self.start,
            "tag":self.tag,"role":role,"script":file,"variables":variables,"at":stamp()})
        env = H["env_for"](self.root/"credentials.pgpass")
        env["PGAPPNAME"] = self.tag+"-"+name
        env["PGOPTIONS"] += (" -c statement_timeout=25s -c transaction_timeout=75s -c lock_timeout=500ms"
            " -c standard_conforming_strings=on -c client_min_messages=warning -c timezone=UTC"
            " -c maintenance_work_mem=8MB -c max_parallel_maintenance_workers=0"
            " -c default_statistics_target=100")
        args = H["args_for"](self.root,role)+["-c",self.gate(role)]
        for k,v in (variables or {}).items():
            args += ["-v",k+"="+str(v)]
        args += ["-f",str(HERE/file) if file else "-"]
        try:
            p = subprocess.run(args,input=sql,env=env,text=True,capture_output=True,timeout=deadline)
        except subprocess.TimeoutExpired as e:
            for suffix,raw in (("stdout",e.stdout),("stderr",e.stderr)):
                self.save(name+"."+suffix,raw.encode() if isinstance(raw,str) else raw or b"")
            self.write(name+"-result.json",{"execution":"client_timeout","at":stamp()})
            raise ValueError("Uncertain timeout; no replay")
        out,err = p.stdout.encode(),p.stderr.encode()
        self.save(name+".stdout",out)
        self.save(name+".stderr",err)
        self.write(name+"-result.json",{"exit_code":p.returncode,"at":stamp(),
            "stdout_sha256":hashlib.sha256(out).hexdigest(),"stderr_sha256":hashlib.sha256(err).hexdigest()})
        parts = p.stdout.split("\n",guard_lines)
        require(p.returncode==0 and not p.stderr.strip() and len(parts)==guard_lines+1
                and all(v.strip()=="1" for v in parts[:-1]), "Unverified SQL execution")
        return parts[-1]

    def load(self, phase):
        previous = PRIOR[phase]
        receipt = json.loads(H["read_owned"](self.directory/(previous+"-verified.json"),limit=10_000_000))
        require(receipt["source"]==self.identity and receipt["start"]==self.start
                and receipt["phase"]==previous,"Stale/wrong phase receipt")
        self.tag,self.catalog = receipt["tag"],receipt["catalog"]
        validate_catalog(self.catalog,self.tag,previous)
        require(self.snapshot()==self.catalog,"Catalog drift; stop")
        require(not os.path.lexists(self.directory/"cleanup-phase-attempt.json"),"Cleanup already attempted")
        # A diagnostic may be skipped, but an incomplete write phase must never be bypassed.
        if phase=="cleanup":
            require(not os.path.lexists(self.directory/"diagnostic-phase-attempt.json")
                    or os.path.lexists(self.directory/"diagnostic-verified.json"),
                    "Unverified diagnostic: investigate before cleanup")

    def phase(self, phase):
        if phase=="setup":
            require(self.snapshot() is None,"Existing fixture")
            self.directory.mkdir(mode=0o700)
            self.tag = "c031-"+secrets.token_hex(12)
        with exclusive(self.directory):
            if phase!="setup":
                self.load(phase)
            self.write(phase+"-phase-attempt.json",{"phase":phase,"source":self.identity,
                "start":self.start,"tag":self.tag,"at":stamp()})
            if phase=="setup":
                raw = self.capture("setup-ddl","lab_admin",file="031-index-types-setup.sql",
                                   variables={"tag":self.tag})
                require(not raw.strip(),"Unexpected setup output")
            elif phase in ("btree","hash","specialized","brin","cleanup"):
                raw = self.capture(phase+"-ddl","lab_admin",sql=transition(phase,self.tag,self.gate("lab_admin")),guard_lines=2)
                require(not raw.strip(),"Unexpected DDL output")
            old = self.catalog
            self.catalog = self.snapshot()
            if phase=="cleanup":
                require(self.catalog is None,"Schema remains after cleanup")
            else:
                validate_catalog(self.catalog,self.tag,phase)
                if old is not None:
                    require(all(old[k]==self.catalog[k] for k in old if k!="relations")
                            and all(old["relations"][n]==self.catalog["relations"][n]
                                    for n in old["relations"].keys() & self.catalog["relations"].keys()),
                            "Retained fixture identity or definition changed")
                raw = self.capture(phase+"-truth","lab_admin",sql="BEGIN READ ONLY;\n"+TRUTH+"\nROLLBACK;")
                validate_truth(json.loads(raw))
                raw = self.capture(phase+"-inventory","lab_admin",file="031-index-types-inventory.sql")
                validate_inventory(json.loads(raw),self.catalog,phase)
                for shape in SHAPES[phase]:
                    name = phase+"-"+shape
                    raw = self.capture(name,"lab_app",file="031-index-types-plan.sql",deadline=10,
                        variables={"shape":shape,"diagnostic":"on" if phase=="diagnostic" else "off"})
                    self.write(name+"-summary.json",plan_result(raw,shape,phase))
                require(self.snapshot()==self.catalog,"Catalog changed during measurements")
            self.write(phase+"-verified.json",{"phase":phase,"source":self.identity,
                "start":self.start,"tag":self.tag,"catalog":self.catalog,"at":stamp()})
        print(phase+" verified; evidence: "+str(self.directory))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=tuple(EXPECTED)+("cleanup",))
    args = cli.parse_args()
    try:
        Lab(Path(os.environ["PG_LAB_ROOT"])).phase(args.phase)
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError, subprocess.SubprocessError):
        cli.exit(2,"Phase not verified; inspect private evidence and disposable lab; never replay uncertain work.\n")


if __name__=="__main__":
    main()
