#!/usr/bin/env python3
"""Fixed PostgreSQL 18 Chapter 028 experiment, isolated Chapter 004 lab only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
PHASES = ("baseline", "higher-target", "restore-target", "dependencies", "mcv", "ndistinct", "cleanup")
SHAPES = {"baseline": ("compatible", "incompatible", "groups"),
          "higher-target": ("compatible",), "restore-target": ("compatible", "incompatible", "groups"),
          "dependencies": ("compatible", "incompatible"), "mcv": ("compatible", "incompatible"),
          "ndistinct": ("groups", "compatible")}
ROWS = {"compatible": 200, "incompatible": 0, "groups": 100}
KINDS = {"dependencies": "f", "mcv": "m", "ndistinct": "d"}
TRUTH = {"rows": 20000, "pairs": 100, "compatible": 200, "incompatible": 0, "pattern": 20000}
IDENTITY = """jsonb_build_object('db_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
 'version',current_setting('server_version_num')::integer)"""
# Catalog-only signature; omit varying relation size, analyze counters and statistics data.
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
   WHERE c.relnamespace=n.oid AND c.relname='correlated' AND a.attnum>0 AND NOT a.attisdropped),
 'objects',coalesce((SELECT jsonb_agg(jsonb_build_object(
    'oid',e.oid::bigint,'name',e.stxname,'schema_oid',e.stxnamespace::bigint,
    'table_oid',e.stxrelid::bigint,'owner',pg_get_userbyid(e.stxowner),
    'tag',obj_description(e.oid,'pg_statistic_ext'),'keys',e.stxkeys::text,
    'kinds',e.stxkind,'target',e.stxstattarget,'has_expression',e.stxexprs IS NOT NULL)
    ORDER BY e.oid)
   FROM pg_statistic_ext e WHERE e.stxnamespace=n.oid OR e.stxrelid IN
       (SELECT c.oid FROM pg_class c WHERE c.relnamespace=n.oid)), '[]'::jsonb))
 FROM pg_namespace n WHERE n.nspname='c028_stats')"""
TRUTH_SQL = """SELECT jsonb_build_object(
 'rows',count(*),'pairs',count(DISTINCT (a,b)),
 'compatible',count(*) FILTER (WHERE a=7 AND b=7),
 'incompatible',count(*) FILTER (WHERE a=7 AND b=8),
 'pattern',count(*) FILTER (WHERE id BETWEEN 1 AND 20000 AND a=(id-1)%100 AND b=a))
 FROM c028_stats.correlated;"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def validate_catalog(cat, token, phase):
    require(isinstance(cat, dict) and re.fullmatch(r"c028-[0-9a-f]{24}", token),
            "Invalid fixture identity")
    schema = cat["schema"]
    require(type(schema["oid"]) is int and schema["oid"] > 0 and
            schema["owner"] == "lab_admin" and schema["tag"] == token, "Unexpected fixture schema")
    rels = cat["relations"]
    require(set(rels) == {"correlated", "correlated_pkey"}, "Unexpected fixture relation set")
    for name, kind in (("correlated", "r"), ("correlated_pkey", "i")):
        obj = rels[name]
        require(type(obj["oid"]) is int and obj["oid"] > 0 and obj["kind"] == kind
                and obj["owner"] == "lab_admin" and obj["tag"] == token and obj["persistence"] == "p"
                and not obj["rls"] and not obj["force_rls"]
                and not any(obj[k] for k in ("triggers", "rules", "inheritance")), "Unexpected relation metadata")
    target = 250 if phase == "higher-target" else None
    require(cat["targets"] == {"id": None, "a": target, "b": target}, "Unexpected PG18 column targets")
    objects = cat["objects"]
    if phase in KINDS:
        require(len(objects) == 1, "Expected precisely one statistics object")
        obj = objects[0]
        require(type(obj["oid"]) is int and obj["oid"] > 0 and obj["name"] == "ab_" + phase
                and obj["schema_oid"] == schema["oid"] and obj["table_oid"] == rels["correlated"]["oid"]
                and obj["owner"] == "lab_admin" and obj["tag"] == token and obj["keys"] == "2 3"
                and obj["kinds"] == [KINDS[phase]] and not obj["has_expression"]
                and obj["target"] == (100 if phase == "mcv" else None), "Unexpected statistics definition")
    else:
        require(objects == [], "Unexpected pre-existing extended statistics")


def validate_inventory(data, phase):
    require(data["default_statistics_target"] == 100 and set(data["columns"]) == {"id", "a", "b"},
            "Missing or unexpected single-column statistics")
    for column in data["columns"].values():
        require(column["null_frac"] == 0 and column["avg_width"] > 0
                and column["n_distinct"] != 0, "Unexpected column distribution evidence")
    ext = data["extended"]
    if phase not in KINDS:
        require(ext == [], "Unexpected extended statistics data")
        return
    require(len(ext) == 1, "Expected collected data for one object")
    obj = ext[0]
    require(obj["name"] == "ab_" + phase and obj["owner"] == "lab_admin"
            and obj["kinds"] == [KINDS[phase]] and obj["columns"] == ["a", "b"],
            "Wrong extended statistics data")
    require(obj["dependencies_present"] is (phase == "dependencies")
            and obj["ndistinct_present"] is (phase == "ndistinct"), "Requested statistics data not populated")
    if phase == "mcv":
        require(type(obj["mcv_entries"]) is int and 0 < obj["mcv_entries"] <= 100,
                "Missing or unexpected MCV entries")
    else:
        require(obj["mcv_entries"] is None, "Unexpected MCV data")


def checked_plan(raw, shape):
    summary = S["parse"](raw.encode())
    root = summary["nodes"][0]
    require(summary["execution_time_ms"] is not None and root["actual_loops"] == 1
            and root["actual_rows_per_loop"] == ROWS[shape]
            and root["estimated_rows_per_invocation"] is not None
            and bool(root["buffers_as_reported_inclusive"]), "Plan did not establish fixture cardinality")
    require(all(n["actual_loops"] is not None and n["actual_total_time_ms_per_loop"] is None
                and n["actual_startup_time_ms_per_loop"] is None for n in summary["nodes"]),
            "Unexpected execution instrumentation")
    estimate, actual = root["estimated_rows_per_invocation"], root["actual_rows_per_loop"]
    q_error = max(actual / estimate, estimate / actual) if actual > 0 and estimate > 0 else None
    return summary, {"estimated": estimate, "actual": actual, "q_error": q_error,
                     "comparison": "positive_counts" if q_error is not None else "zero_count",
                     "execution_time_ms": summary["execution_time_ms"]}


def phase_sql(phase, token, gate):
    require(re.fullmatch(r"c028-[0-9a-f]{24}", token), "Invalid tag")
    sql = "BEGIN;\nSET LOCAL statement_timeout='15s';\nSET LOCAL lock_timeout='1s';\n"
    sql += ("LOCK TABLE c028_stats.correlated IN ACCESS EXCLUSIVE MODE NOWAIT;\n" if phase == "cleanup"
            else "LOCK TABLE c028_stats.correlated IN SHARE UPDATE EXCLUSIVE MODE NOWAIT;\n")
    sql += gate + "\n"
    if phase in ("higher-target", "restore-target"):
        target = "250" if phase == "higher-target" else "DEFAULT"
        for column in ("a", "b"):
            sql += f"ALTER TABLE c028_stats.correlated ALTER COLUMN {column} SET STATISTICS {target};\n"
    elif phase in KINDS:
        if phase == "mcv":
            sql += "DROP STATISTICS c028_stats.ab_dependencies;\n"
        if phase == "ndistinct":
            sql += "DROP STATISTICS c028_stats.ab_mcv;\n"
        sql += f"CREATE STATISTICS c028_stats.ab_{phase} ({phase}) ON a,b FROM c028_stats.correlated;\n"
        sql += f"COMMENT ON STATISTICS c028_stats.ab_{phase} IS '{token}';\n"
        if phase == "mcv":
            sql += "ALTER STATISTICS c028_stats.ab_mcv SET STATISTICS 100;\n"
    elif phase == "cleanup":
        return sql + "DROP STATISTICS c028_stats.ab_ndistinct;\nDROP TABLE c028_stats.correlated;\nDROP SCHEMA c028_stats;\nCOMMIT;\n"
    else:
        raise ValueError("Unknown phase")
    return sql + "SET LOCAL default_statistics_target=100;\nANALYZE c028_stats.correlated;\nCOMMIT;\n"


class Lab:
    def __init__(self, root):
        self.root = root
        H["guard"](root)
        H["check_client"](root)
        self.start = H["admin_start"](root)
        self.identity = json.loads(H["admin_value"](root, IDENTITY, self.start))
        require(type(self.identity["db_oid"]) is int and 180000 <= self.identity["version"] < 190000,
                "Invalid source identity")
        self.directory = root / "evidence-028"
        self.token = None
        self.catalog = None

    def save(self, filename, raw):
        H["private_write"](self.directory / filename, raw)

    def write(self, filename, value):
        self.save(filename, encode(value))

    def read(self, filename):
        return json.loads(H["read_owned"](self.directory / filename, limit=10_000_000))

    def snapshot(self):
        return json.loads(H["admin_value"](self.root, "coalesce(" + CATALOG + ",'null'::jsonb)", self.start))

    def gate(self, role):
        conditions = [H["predicate"](self.root, role, start=self.start),
                      f"extract(epoch FROM pg_postmaster_start_time())::text='{self.start}'",
                      IDENTITY + "=" + literal(json.dumps(self.identity)) + "::jsonb",
                      "coalesce(" + CATALOG + ",'null'::jsonb)=" +
                      literal(json.dumps(self.catalog)) + "::jsonb"]
        return "SELECT 1 / CASE WHEN (" + ") AND (".join(conditions) + ") THEN 1 ELSE 0 END;"

    def invoke(self, role, action, sql=None, file=None, variables=None):
        env = H["env_for"](self.root / "credentials.pgpass")
        env["PGAPPNAME"] = self.token + "-" + action
        env["PGOPTIONS"] += (" -c statement_timeout=15s -c lock_timeout=1s -c transaction_timeout=30s"
                             " -c default_statistics_target=100 -c standard_conforming_strings=on"
                             " -c idle_in_transaction_session_timeout=5s -c client_min_messages=warning")
        args = H["args_for"](self.root, role) + ["-c", self.gate(role)]
        for name, value in (variables or {}).items():
            args += ["-v", name + "=" + value]
        args += ["-f", str(HERE / file) if file else "-"]
        return subprocess.run(args, input=sql, env=env, text=True, capture_output=True, timeout=40)

    def capture(self, action, *, role, sql=None, file=None, variables=None, guard_lines=1):
        self.write(action + "-attempt.json", {"source": self.identity, "start": self.start, "token": self.token,
                   "at": stamp(), "role": role, "script": file, "variables": variables})
        try:
            p = self.invoke(role, action, sql, file, variables)
        except subprocess.TimeoutExpired as exc:
            for suffix, raw in (("stdout", exc.stdout), ("stderr", exc.stderr)):
                self.save(action + "." + suffix, raw.encode() if isinstance(raw, str) else raw or b"")
            self.write(action + "-result.json", {"execution": "client_timeout", "validated": False})
            raise ValueError("Uncertain client deadline; do not replay")
        output, error = p.stdout.encode(), p.stderr.encode()
        self.save(action + ".stdout", output)
        self.save(action + ".stderr", error)
        self.write(action + "-result.json", {"exit_code": p.returncode,
                   "stdout_sha256": hashlib.sha256(output).hexdigest(),
                   "stderr_sha256": hashlib.sha256(error).hexdigest()})
        parts = p.stdout.split("\n", guard_lines)
        require(p.returncode == 0 and not p.stderr.strip() and len(parts) == guard_lines + 1
                and all(x.strip() == "1" for x in parts[:-1]), "Capture or guard failed")
        return parts[-1]

    def previous(self, phase):
        H["owned"](self.directory, directory=True, mode=0o700)
        prior = PHASES[PHASES.index(phase)-1]
        record = self.read(prior + "-verified.json")
        require(record["phase"] == prior and record["source"] == self.identity and record["start"] == self.start
                and record["validated"] is True, "Prior phase missing or stale")
        self.token, self.catalog = record["token"], record["catalog"]
        validate_catalog(self.catalog, self.token, prior)
        require(self.snapshot() == self.catalog, "Fixture metadata changed")

    def phase(self, phase):
        if phase == "baseline":
            require(self.snapshot() is None, "Unexpected existing schema")
            self.directory.mkdir(mode=0o700)
            self.token = "c028-" + secrets.token_hex(12)
        else:
            self.previous(phase)
        # Receipt precedes every phase, including destructive cleanup. Never delete it to retry.
        self.write(phase + "-phase-attempt.json", {"source": self.identity, "start": self.start,
                   "token": self.token, "phase": phase, "at": stamp()})
        if phase == "baseline":
            result = self.capture("baseline-maintenance", role="lab_admin",
                                  file="028-statistics-setup.sql", variables={"tag": self.token})
        else:
            result = self.capture(phase + "-maintenance", role="lab_admin",
                                  sql=phase_sql(phase, self.token, self.gate("lab_admin")), guard_lines=2)
        require(not result.strip(), "Unexpected maintenance output")
        after = self.snapshot()
        if phase == "cleanup":
            require(after is None, "Fixture still exists")
            self.write("cleanup-verified.json", {"validated": True, "phase": phase, "source": self.identity,
                       "start": self.start, "token": self.token, "catalog": None, "at": stamp()})
            return
        validate_catalog(after, self.token, phase)
        if self.catalog is not None:
            require(after["schema"] == self.catalog["schema"] and after["relations"] == self.catalog["relations"],
                    "Fixture base metadata changed during maintenance")
        self.catalog = after
        truth = json.loads(self.capture(phase + "-truth", role="lab_admin", sql=TRUTH_SQL))
        require(truth == TRUTH, "Fixture truth differs from expected distribution")
        self.write(phase + "-truth.json", truth)
        inventory = json.loads(self.capture(phase + "-inventory", role="lab_admin", file="028-statistics-inventory.sql"))
        validate_inventory(inventory, phase)
        self.write(phase + "-inventory.json", inventory)
        comparisons = {}
        for shape in SHAPES[phase]:
            name = phase + "-" + shape
            raw = self.capture(name, role="lab_app", file="028-statistics-plan.sql", variables={"shape": shape})
            summary, comparison = checked_plan(raw, shape)
            self.save(name + ".json", raw.encode())
            self.write(name + "-summary.json", summary)
            comparisons[shape] = comparison
        require(self.snapshot() == self.catalog, "Fixture metadata changed during captures")
        self.write(phase + "-verified.json", {"validated": True, "phase": phase, "source": self.identity,
                   "start": self.start, "token": self.token, "catalog": self.catalog, "truth": truth,
                   "comparisons": comparisons, "at": stamp()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=PHASES)
    args = parser.parse_args()
    try:
        Lab(Path(os.environ["PG_LAB_ROOT"])).phase(args.phase)
        print(args.phase + ": verified; retain private evidence.")
        return 0
    except (KeyError, TypeError, ValueError, OSError, OverflowError, RecursionError, subprocess.SubprocessError):
        print("Phase not verified. Inspect private evidence; do not replay an uncertain phase.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
