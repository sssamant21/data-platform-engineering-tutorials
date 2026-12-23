#!/usr/bin/env python3
"""Fixed Chapter 027 lab actions; isolated Chapter 004 PostgreSQL 18 primary only."""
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
RELATIONS = {"items": "r", "items_pkey": "i", "items_grp_idx": "i",
             "mutation_probe": "r", "mutation_probe_pkey": "i", "probe_seq": "S"}
READ_MODES = {"estimated": "estimated", "executed": "executed", "repeat": "executed",
              "recovered": "estimated", "generic": "generic",
              "prepared-custom": "prepared-custom", "prepared-generic": "prepared-generic"}
UNTOUCHED = {"rows": 0, "last_value": 1, "is_called": False}
ADVANCED = {"rows": 0, "last_value": 1, "is_called": True}
IDENTITY = """jsonb_build_object('db_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
 'version',current_setting('server_version_num')::integer)"""
STATE = """SELECT jsonb_build_object('rows',(SELECT count(*) FROM c027_plans.mutation_probe),
 'last_value',(SELECT last_value FROM c027_plans.probe_seq),
 'is_called',(SELECT is_called FROM c027_plans.probe_seq));"""
NEGATIVE = """BEGIN READ ONLY;
EXPLAIN (ANALYZE TRUE, TIMING FALSE, FORMAT JSON) SELECT nextval('c027_plans.probe_seq');
ROLLBACK;
"""
# Catalog-only identity: do not open the protected items relation to inspect its lock.
CATALOG = """(SELECT jsonb_build_object(
 'schema_oid',n.oid::bigint,'owner',pg_get_userbyid(n.nspowner),'tag',obj_description(n.oid,'pg_namespace'),
 'relations', (SELECT jsonb_object_agg(c.relname,jsonb_build_object(
   'oid',c.oid::bigint,'kind',c.relkind,'owner',pg_get_userbyid(c.relowner),
   'tag',obj_description(c.oid,'pg_class'),'persistence',c.relpersistence,
   'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,'acl',c.relacl,
   'attributes',(SELECT jsonb_agg(jsonb_build_array(a.attnum,a.attname,a.atttypid,a.attnotnull,
      a.attisdropped,a.attgenerated,a.attidentity,d.adbin::text) ORDER BY a.attnum)
     FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
     WHERE a.attrelid=c.oid AND a.attnum>0),
   'index',(SELECT to_jsonb(i) FROM pg_index i WHERE i.indexrelid=c.oid),
   'sequence',(SELECT to_jsonb(s) FROM pg_sequence s WHERE s.seqrelid=c.oid),
   'triggers',(SELECT count(*) FROM pg_trigger t WHERE t.tgrelid=c.oid),
   'rules',(SELECT count(*) FROM pg_rewrite w WHERE w.ev_class=c.oid),
   'inheritance',(SELECT count(*) FROM pg_inherits i WHERE i.inhrelid=c.oid OR i.inhparent=c.oid)))
   FROM pg_class c WHERE c.relnamespace=n.oid))
 FROM pg_namespace n WHERE n.nspname='c027_plans')"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def validate_catalog(cat, token):
    require(isinstance(cat, dict) and cat["owner"] == "lab_admin" and cat["tag"] == token
            and type(cat["schema_oid"]) is int, "Wrong fixture schema identity")
    require(set(cat["relations"]) == set(RELATIONS), "Unexpected fixture relation set")
    for name, kind in RELATIONS.items():
        item = cat["relations"][name]
        require(type(item["oid"]) is int and item["kind"] == kind
                and item["owner"] == "lab_admin" and item["tag"] == token
                and item["persistence"] == "p" and not item["rls"] and not item["force_rls"]
                and not any(item[k] for k in ("triggers", "rules", "inheritance")),
                "Unexpected fixture object metadata")


def provision_sql(token):
    sql = """BEGIN;
SET LOCAL statement_timeout='15s';
SET LOCAL lock_timeout='500ms';
CREATE SCHEMA c027_plans AUTHORIZATION lab_admin;
CREATE TABLE c027_plans.items (id integer PRIMARY KEY, grp integer, payload text) USING heap;
INSERT INTO c027_plans.items
SELECT i,i%100,repeat('x',128) FROM generate_series(1,20000) AS g(i);
CREATE INDEX items_grp_idx ON c027_plans.items USING btree(grp);
CREATE SEQUENCE c027_plans.probe_seq START 1 CACHE 1;
CREATE TABLE c027_plans.mutation_probe (
 id bigint PRIMARY KEY DEFAULT nextval('c027_plans.probe_seq'::regclass), payload text
) USING heap;
ALTER SEQUENCE c027_plans.probe_seq OWNED BY c027_plans.mutation_probe.id;
GRANT USAGE ON SCHEMA c027_plans TO lab_app;
GRANT SELECT ON c027_plans.items TO lab_app;
GRANT SELECT,INSERT ON c027_plans.mutation_probe TO lab_app;
GRANT USAGE,SELECT ON SEQUENCE c027_plans.probe_seq TO lab_app;
ANALYZE c027_plans.items;
"""
    require(re.fullmatch(r"c027-[0-9a-f]{24}", token), "Invalid fixture tag")
    sql += f"COMMENT ON SCHEMA c027_plans IS '{token}';\n"
    for relation, kind in RELATIONS.items():
        obj = {"r": "TABLE", "i": "INDEX", "S": "SEQUENCE"}[kind]
        sql += f"COMMENT ON {obj} c027_plans.{relation} IS '{token}';\n"
    return sql + "COMMIT;\n"


def expected_error(p, code):
    # psql -f with ON_ERROR_STOP returns 3; the successful guard is the only stdout.
    errors = re.findall(r"(?m)(?:^|:\s)(?:ERROR|FATAL|PANIC):[^\n]*", p.stderr)
    return (p.returncode == 3 and p.stdout.strip() == "1" and len(errors) == 1
            and re.search(r":\s+" + code + r":", errors[0]) is not None)


def checked_plan(stdout, executed, rows=None, wal=False):
    guard, separator, raw = stdout.partition("\n")
    require(guard.strip() == "1" and separator, "Missing session guard")
    summary = S["parse"](raw.encode())
    nodes = summary["nodes"]
    require((summary["execution_time_ms"] is not None) == executed,
            "Plan execution summary does not match requested mode")
    require(all((n["actual_loops"] is not None) == executed for n in nodes),
            "Unexpected actual observations")
    if executed:
        root = nodes[0]
        require(root["actual_loops"] == 1 and root["actual_rows_per_loop"] == rows,
                "Unexpected root result cardinality")
        require(bool(root["buffers_as_reported_inclusive"]), "Missing buffer observations")
        require(all(n["actual_startup_time_ms_per_loop"] is None and
                    n["actual_total_time_ms_per_loop"] is None for n in nodes),
                "Unexpected node timing")
        if wal:
            require("WAL Records" in root["wal_as_reported_inclusive"], "Missing WAL observations")
    return raw.encode(), summary


class Lab:
    def __init__(self, root):
        self.root = root
        self.directory = root / "evidence-027"
        H["guard"](root)
        H["check_client"](root)
        self.start = H["admin_start"](root)
        self.identity = json.loads(H["admin_value"](root, IDENTITY, self.start))
        require(type(self.identity["db_oid"]) is int and 180000 <= self.identity["version"] < 190000,
                "Unexpected database identity")
        self.run = None

    def save(self, name, data):
        H["private_write"](self.directory / name, data)

    def write(self, name, value):
        self.save(name, encoded(value))

    def read(self, name):
        return json.loads(H["read_owned"](self.directory / name, limit=10_000_000))

    def catalog(self):
        return json.loads(H["admin_value"](self.root, "coalesce(" + CATALOG + ",'null'::jsonb)", self.start))

    def load(self):
        H["owned"](self.directory, directory=True, mode=0o700)
        require(not os.path.lexists(self.directory / "cleanup-attempt.json"), "Cleanup already attempted")
        self.run = self.read("fixture.json")
        require(self.run["identity"] == self.identity and self.run["start"] == self.start
                and re.fullmatch(r"c027-[0-9a-f]{24}", self.run["token"]), "Stale fixture identity")
        validate_catalog(self.run["catalog"], self.run["token"])
        require(self.catalog() == self.run["catalog"], "Fixture metadata changed")

    def gate(self, role, fixture=True):
        predicates = [H["predicate"](self.root, role, start=self.start),
                      f"extract(epoch FROM pg_postmaster_start_time())::text='{self.start}'",
                      IDENTITY + "=" + literal(json.dumps(self.identity)) + "::jsonb"]
        if fixture:
            predicates.append(CATALOG + "=" + literal(json.dumps(self.run["catalog"])) + "::jsonb")
        return "SELECT 1 / CASE WHEN (" + ") AND (".join(predicates) + ") THEN 1 ELSE 0 END;"

    def invoke(self, role, action, sql=None, file=None, mode=None, fixture=True, holder=False):
        env = H["env_for"](self.root / "credentials.pgpass")
        env["PGAPPNAME"] = (self.run["token"] if self.run else "c027-provision") + "-" + action
        env["PGOPTIONS"] += (" -c statement_timeout=35s -c transaction_timeout=40s"
                             if holder else " -c statement_timeout=5s -c transaction_timeout=25s")
        env["PGOPTIONS"] += " -c standard_conforming_strings=on -c lock_timeout=500ms -c idle_in_transaction_session_timeout=5s"
        args = H["args_for"](self.root, role) + ["-c", self.gate(role, fixture)]
        if mode:
            args += ["-v", "mode=" + mode]
        args += ["-f", str(HERE / file) if file else "-"]
        # The holder emits only fixed readiness text; no interactive input.
        return subprocess.run(args, input=sql, env=env, text=True, capture_output=not holder,
                              timeout=45 if holder else 30)

    def capture(self, action, **kwargs):
        self.write(action + "-attempt.json", {"action": action, "at": timestamp(),
                   "source": self.identity, "start": self.start, "role": kwargs["role"],
                   "mode": kwargs.get("mode"), "script": kwargs.get("file"),
                   "token": self.run["token"] if self.run else None})
        try:
            p = self.invoke(action=action, **kwargs)
        except subprocess.TimeoutExpired as exc:
            self.save(action + ".stdout", exc.stdout.encode() if isinstance(exc.stdout, str) else exc.stdout or b"")
            self.save(action + ".stderr", exc.stderr.encode() if isinstance(exc.stderr, str) else exc.stderr or b"")
            self.write(action + "-result.json", {"execution": "client_timeout", "validated": False})
            raise ValueError("Client timeout; attempt cannot be replayed")
        out, err = p.stdout.encode(), p.stderr.encode()
        self.save(action + ".stdout", out)
        self.save(action + ".stderr", err)
        self.write(action + "-result.json", {"exit_code": p.returncode,
                   "stdout_sha256": hashlib.sha256(out).hexdigest(),
                   "stderr_sha256": hashlib.sha256(err).hexdigest()})
        return p

    def passed(self, action, **extra):
        self.write(action + "-verified.json", {"validated": True, "at": timestamp(), **extra})

    def previous(self, action):
        require(self.read(action + "-verified.json")["validated"] is True, "Required prior capture not verified")

    def provision(self):
        self.directory.mkdir(mode=0o700)  # Exclusive, never overwrite private evidence.
        token = "c027-" + secrets.token_hex(12)
        require(self.catalog() is None, "Fixture schema already exists")
        self.write("provision-intent.json", {"token": token, "identity": self.identity, "start": self.start})
        p = self.capture("provision", role="lab_admin", sql=provision_sql(token), fixture=False)
        require(p.returncode == 0 and p.stdout.strip() == "1" and not p.stderr.strip(),
                "Provision not confirmed; inspect private evidence, do not retry")
        cat = self.catalog()
        validate_catalog(cat, token)
        self.run = {"identity": self.identity, "start": self.start, "token": token, "catalog": cat}
        self.write("fixture.json", self.run)
        self.passed("provision")

    def state(self):
        p = self.invoke("lab_app", "state", sql=STATE)
        require(p.returncode == 0 and not p.stderr.strip(), "Could not check mutation state")
        guard, _, raw = p.stdout.partition("\n")
        require(guard.strip() == "1", "Missing state guard")
        value = json.loads(raw)
        require(set(value) == set(UNTOUCHED) and type(value["rows"]) is int
                and type(value["last_value"]) is int and type(value["is_called"]) is bool,
                "Invalid mutation state")
        return value

    def holder_state(self):
        token = self.run["token"] + "-holder"
        oid = self.run["catalog"]["relations"]["items"]["oid"]
        expression = f"""coalesce((SELECT jsonb_agg(jsonb_build_array(a.pid,a.backend_start) ORDER BY a.pid)
 FROM pg_stat_activity a WHERE a.datname='ops_lab' AND a.usename='lab_admin'
 AND a.application_name='{token}' AND EXISTS (SELECT 1 FROM pg_locks l
 WHERE l.pid=a.pid AND l.locktype='relation' AND l.database={self.identity['db_oid']}
 AND l.relation={oid} AND l.mode='AccessExclusiveLock' AND l.granted)), '[]'::jsonb)"""
        return json.loads(H["admin_value"](self.root, expression, self.start))

    def holder(self):
        self.write("holder-attempt.json", {"token": self.run["token"], "at": timestamp()})
        sql = ("BEGIN;\nLOCK TABLE c027_plans.items IN ACCESS EXCLUSIVE MODE NOWAIT;\n"
               + self.gate("lab_admin") + "\n"
               + "\\echo HOLDER_READY: run locked-estimate in the other terminal now\n"
               + "SELECT pg_sleep(30);\nROLLBACK;\n")
        p = self.invoke("lab_admin", "holder", sql=sql, holder=True)
        require(p.returncode == 0, "Holder ended unsuccessfully; verify rollback before continuing")
        require(self.holder_state() == [], "Holder lock remains")
        self.passed("holder")

    def read_capture(self, action):
        locked = action == "locked-estimate"
        mode = "estimated" if locked else READ_MODES[action]
        if action == "recovered":
            self.previous("locked-estimate")
            self.previous("holder")
            require(self.holder_state() == [], "Holder still active")
        before = self.holder_state() if locked else None
        if locked:
            require(len(before) == 1, "Exactly one verified holder must own the incompatible lock")
        p = self.capture(action, role="lab_app", file="027-read-plan.sql", mode=mode)
        if locked:
            after = self.holder_state()
            require(expected_error(p, "55P03") and before == after,
                    "Not a verified planning lock timeout; inspect private diagnostics")
            self.passed(action, sqlstate="55P03", holder=before)
        else:
            require(p.returncode == 0 and not p.stderr.strip(), "Plan capture failed")
            raw, summary = checked_plan(p.stdout, mode == "executed", rows=3)
            self.save(action + ".json", raw)
            self.write(action + "-summary.json", summary)
            self.passed(action)

    def mutation(self, action):
        before = self.state()
        if action == "write-estimate":
            require(before == UNTOUCHED, "Mutation fixture not untouched")
            p = self.capture(action, role="lab_app", file="027-write-plan-rollback.sql", mode="estimated")
            expected = UNTOUCHED
        elif action == "write-execute":
            self.previous("write-estimate")
            require(before == UNTOUCHED, "Mutation fixture not untouched; never replay")
            # capture creates the exclusive attempt receipt BEFORE executing SQL.
            p = self.capture(action, role="lab_app", file="027-write-plan-rollback.sql", mode="executed")
            expected = ADVANCED
        else:
            self.previous("write-execute")
            require(before == ADVANCED, "Mutation fixture state not as expected")
            p = self.capture(action, role="lab_app", sql=NEGATIVE)
            require(expected_error(p, "25006"), "Not the expected read-only sequence rejection")
            after = self.state()
            require(after == before, "Mutation state changed")
            self.passed(action, sqlstate="25006", before=before, after=after)
            return
        require(p.returncode == 0 and not p.stderr.strip(), "Mutation plan failed; do not replay")
        raw, summary = checked_plan(p.stdout, action == "write-execute", rows=1, wal=True)
        after = self.state()
        require(after == expected, "Unexpected post-rollback mutation state")
        self.save(action + ".json", raw)
        self.write(action + "-summary.json", summary)
        self.passed(action, before=before, after=after)

    def cleanup(self):
        require(self.holder_state() == [], "Holder still active")
        token = self.run["token"]
        active = H["admin_value"](self.root,
            f"(SELECT count(*) FROM pg_stat_activity WHERE datname='ops_lab' AND application_name LIKE '{token}-%')",
            self.start)
        require(active == "0", "Fixture actors remain")
        p = self.capture("cleanup", role="lab_admin", sql=
            "BEGIN;\nLOCK TABLE c027_plans.items, c027_plans.mutation_probe IN ACCESS EXCLUSIVE MODE NOWAIT;\n"
            + self.gate("lab_admin") + "\nDROP TABLE c027_plans.mutation_probe;\n"
            "DROP TABLE c027_plans.items;\nDROP SCHEMA c027_plans;\nCOMMIT;\n")
        require(p.returncode == 0 and not p.stderr.strip() and p.stdout.split() == ["1", "1"]
                and self.catalog() is None, "Cleanup not confirmed; inspect before any manual recovery")
        self.passed("cleanup")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["provision", *READ_MODES, "holder", "locked-estimate",
                        "write-estimate", "write-execute", "read-only-negative", "cleanup"])
    args = parser.parse_args()
    try:
        lab = Lab(Path(os.environ["PG_LAB_ROOT"]))
        if args.action == "provision":
            lab.provision()
        else:
            lab.load()
            if args.action == "holder":
                lab.holder()
            elif args.action == "cleanup":
                lab.cleanup()
            elif args.action in READ_MODES or args.action == "locked-estimate":
                lab.read_capture(args.action)
            else:
                lab.mutation(args.action)
        print(args.action + ": verified; retain private evidence.")
    except (KeyError, TypeError, ValueError, OSError, OverflowError, RecursionError, subprocess.SubprocessError):
        print("Lab action not verified. Inspect private evidence and preconditions; never replay uncertain writes.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
