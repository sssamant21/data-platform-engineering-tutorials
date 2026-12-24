"""Exercise two archive formats on reserved PostgreSQL 18 databases."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import monotonic_ns

SQL = Path(__file__).resolve().parents[1] / "labs/sql"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def execute(env, *args):
    result = subprocess.run(args, env=env, text=True, encoding="utf-8", capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=90)
    require(result.returncode == 0 and not result.stderr.strip(),
            f"{args[0]} failed or emitted diagnostics. Review private lab logs.")
    return result.stdout.strip()


def manifest(path):
    require(not path.is_symlink(), "Unexpected link")
    files = [path] if path.is_file() else sorted(path.rglob("*"))
    output = {}
    for item in files:
        require(not item.is_symlink(), "Unexpected archive link")
        if item.is_dir():
            continue
        require(item.is_file(), "Invalid archive member")
        with item.open("rb") as f:
            output[item.relative_to(path.parent).as_posix()] = hashlib.file_digest(f, "sha256").hexdigest()
    require(output and (path.is_file() or (path / "toc.dat").is_file()), "Incomplete archive")
    return output


def probe(env, db, identity, task, expected):
    out = execute(env, "psql", "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1",
                  "-v", "expected_db="+db, "-v", "expected_id="+identity,
                  "-d", "service="+db, "-f", str(SQL / f"062-{task}.sql"))
    require(out == expected, "Missing confirmation for "+db+" "+task)


def drill(source, target, parent):
    require(source != target and all(re.fullmatch(r"[1-9][0-9]{0,19}", v)
                                     for v in (source, target)), "Use distinct system identifiers")
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith("PG")}
    env.update(PGSERVICEFILE=os.environ["PGSERVICEFILE"], PGPASSFILE=os.environ["PGPASSFILE"],
               PGCLIENTENCODING="UTF8", PGSSLMODE="verify-full", PGGSSENCMODE="disable",
               PGCONNECT_TIMEOUT="4", LC_ALL="C")
    versions = {}
    for tool in ("psql","pg_dump","pg_restore"):
        versions[tool] = execute(env, tool, "--version")
        require(re.search(r"\(PostgreSQL\) 18(?:\.|\s|$)", versions[tool]), "Expected version 18")
    folder = Path(tempfile.mkdtemp(prefix="ch062-", dir=parent)).resolve()
    print(folder, flush=True)
    for db in ("ch062_custom","ch062_directory"):
        probe(env, db, target, "empty", "schema-absent")
    probe(env, "ch062_source", source, "empty", "schema-absent")
    probe(env, "ch062_source", source, "fixture", "fixture-ready")
    probe(env, "ch062_source", source, "verify", "source-verified")
    results = {}
    for kind in ("custom","directory"):
        db = "ch062_"+kind
        archive = folder / ("orders.dump" if kind=="custom" else "orders.dir")
        jobs = [] if kind=="custom" else ["--jobs=2"]
        start = monotonic_ns()
        execute(env, "pg_dump", "-w", "-d", "service=ch062_source", "--schema=ch062",
                "--format="+kind, *jobs, "--file", str(archive))
        dumped = monotonic_ns()
        members = manifest(archive)
        toc = execute(env, "pg_restore", "--list", str(archive))
        require(all(item in toc for item in ("TABLE DATA ch062 orders ",
                    "SEQUENCE SET ch062 orders_order_id_seq ")), "Incomplete TOC")
        (folder / (kind+".toc")).write_text(toc+"\n", encoding="utf-8")
        probe(env, db, target, "empty", "schema-absent")
        require(members == manifest(archive), "Changed archive")
        restore_start = monotonic_ns()
        execute(env, "pg_restore", "-w", "-d", "service="+db, "--exit-on-error",
                *(jobs or ["--single-transaction"]), str(archive))
        restored = monotonic_ns()
        probe(env, db, target, "verify", "target-verified")
        results[kind] = dict(database=db, dump_ns=dumped-start, restore_ns=restored-restore_start,
                             sha256=members)
    probe(env, "ch062_source", source, "verify", "source-verified")
    record = dict(source=source, target=target, versions=versions, formats=results,
                  globals_review="pending", independent_reader="pending", service_recovery="pending")
    (folder / "verified.json").write_text(json.dumps(record, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-id", required=True)
    p.add_argument("--target-id", required=True)
    p.add_argument("--private-dir", required=True, type=Path)
    p.add_argument("--reserved-disposable-lab", required=True, action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    drill(args.source_id, args.target_id, args.private_dir)
