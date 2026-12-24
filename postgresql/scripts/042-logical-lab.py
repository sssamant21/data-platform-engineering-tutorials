"""One-shot logical recovery drill for a reserved Chapter 004 lab."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs" / "sql"
EXPECTED = b"1\n10000|499950.00|3333|0|1|1|2|10001\n"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def drill(root):
    H["guard"](root)
    for tool in ("psql", "pg_dump", "pg_restore", "pg_dumpall", "createdb"):
        H["check_client"](root, tool)
    start = H["admin_start"](root)
    folder = Path(tempfile.mkdtemp(prefix="evidence-042-", dir=root))
    print(folder, flush=True)
    env = H["env_for"](root / "credentials.pgpass")
    env.update(PGAPPNAME="chapter042", PGOPTIONS="-c search_path=pg_catalog -c lock_timeout=2s -c statement_timeout=45s")
    evidence = {"primary_start": start, "steps": {}}

    def save(name, data):
        H["private_write"](folder / name, data)

    def run(name, cmd, data=None):
        require(H["admin_start"](root) == start, "Primary changed")
        stamp = datetime.now(timezone.utc).isoformat()
        before = time.monotonic()
        result = subprocess.run(cmd, input=data, capture_output=True, timeout=90,
                                env=env, cwd=folder, umask=0o077)
        elapsed = time.monotonic() - before
        save(name + ".stderr", result.stderr)
        save(name + ".stdout", result.stdout)
        require(result.returncode == 0 and not result.stderr.strip(), name + " failed or emitted diagnostics")
        evidence["steps"][name] = {"start_utc": stamp, "elapsed_seconds": elapsed}
        return result.stdout

    source, target = "ch042_source", "ch042_restore"

    def sql(name, database, file=None):
        condition = H["predicate"](root, "lab_admin").replace("'ops_lab'", repr(database))
        condition += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
        if database == "postgres":
            condition += " AND NOT EXISTS (SELECT FROM pg_database WHERE datname IN ('ch042_source','ch042_restore'))"
        else:
            condition += " AND (SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database())=current_user"
            if file != "verify":
                condition += " AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace)"
        cmd = H["args_for"](root, "lab_admin")
        cmd[-1] = database
        cmd += ["-c", "SELECT 1 / CASE WHEN " + condition + " THEN 1 ELSE 0 END"]
        if file:
            cmd += ["-f", str(SQL / f"042-{file}.sql")]
        expected = {"fixture": b"1\n10000\n", "verify": EXPECTED, None: b"1\n"}
        require(run(name, cmd) == expected[file], name + " unexpected evidence")

    endpoint = ["-w", "-h", "127.0.0.1", "-p", "55432", "-U", "lab_admin"]
    sql("preflight", "postgres")
    for db in (source, target):
        run("create-" + db, ["createdb", *endpoint, "--maintenance-db=postgres", "-T", "template0", db])
    sql("source", source, "fixture")
    sql("before", source, "verify")
    archive = run("dump", ["pg_dump", *endpoint, "-Fc", "-d", source])
    require(archive.startswith(b"PGDMP"), "Missing custom archive")
    evidence.update(size=len(archive), sha256=hashlib.sha256(archive).hexdigest())
    require(b"TABLE DATA public ch042_orders " in run("toc", ["pg_restore", "--list"], archive),
            "No fixture data in archive")
    globals_sql = run("globals", ["pg_dumpall", *endpoint, "-l", "postgres",
                                  "--globals-only", "--no-role-passwords"])
    require(b"CREATE ROLE lab_admin;" in globals_sql, "Missing lab administrator definition")
    sql("target", target)
    saved = H["read_owned"](folder / "dump.stdout", limit=4_000_000)
    require(saved == archive, "Saved dump changed")
    run("restore", ["pg_restore", *endpoint, "--single-transaction", "--exit-on-error",
                    "--no-owner", "--no-privileges", "-d", target], saved)
    sql("restored", target, "verify")
    sql("after", source, "verify")
    evidence["validated_utc"] = datetime.now(timezone.utc).isoformat()
    save("verified.json", (json.dumps(evidence, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-disposable-lab", action="store_true", required=True)
    parser.parse_args()
    drill(Path(os.environ["PG_LAB_ROOT"]))
