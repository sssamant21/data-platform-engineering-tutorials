"""One synthetic schema on two separately initialized, disposable PostgreSQL 18 clusters."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
from time import monotonic_ns


def require(ok, message):
    if not ok:
        raise ValueError(message)


def execute(args, env, timeout=30):
    proc = subprocess.run(args, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)
    require(proc.returncode == 0 and not proc.stderr.strip(),
            f"{args[0]} failed or emitted diagnostics. Review private lab logs.")
    return proc.stdout.strip()


def check_ids(source, target):
    for value in (source, target):
        require(re.fullmatch(r"[1-9][0-9]{0,19}", value), "Invalid system identifier")
    require(source != target, "Use two independently initialized clusters")


def sql(env, side, identity, statement, empty=False):
    name = "ch061_" + side
    guard = f"""SELECT 1 / CASE WHEN system_identifier::text='{identity}'
        AND current_database()='{name}' AND session_user='ch061_owner' AND current_user=session_user
        AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
        AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
        AND EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT
         (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
        AND has_database_privilege(current_database(),'CREATE')
        {"AND to_regnamespace('ch061') IS NULL" if empty else ""}
        THEN 1 ELSE 0 END FROM pg_control_system();"""
    return execute(["psql", "-X", "-qAtw", "-v", "ON_ERROR_STOP=1", "-d", "service="+name,
                    "-c", "BEGIN", "-c", "SET LOCAL search_path=pg_catalog",
                    "-c", guard, "-c", statement, "-c", "COMMIT"], env)


def verify(env, side, identity, rows):
    query = """SELECT json_build_object('rows',json_agg(json_build_array(id,note) ORDER BY id),
        'pk',EXISTS (SELECT FROM pg_constraint WHERE conrelid='ch061.probe'::regclass
          AND contype='p' AND conkey=ARRAY[1]::smallint[]),
        'columns',(SELECT json_agg(json_build_array(attname,atttypid::regtype::text,attnotnull)
           ORDER BY attnum) FROM pg_attribute WHERE attrelid='ch061.probe'::regclass
           AND attnum>0 AND NOT attisdropped)) FROM ch061.probe"""
    lines = sql(env, side, identity, query).splitlines()
    require(len(lines) == 2 and lines[0] == "1", "Missing guarded result")
    require(json.loads(lines[1]) == dict(rows=rows, pk=True,
            columns=[["id","integer",True],["note","text",True]]), "Wrong rows or constraints")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def drill(source, target, parent):
    check_ids(source, target)
    env = {k: os.environ[k] for k in ("PATH","HOME","PGSERVICEFILE","PGPASSFILE")}
    env.update(LC_ALL="C", PGCONNECT_TIMEOUT="4", PGSSLMODE="verify-full",
               PGGSSENCMODE="disable", PGAPPNAME="ch061", PGCLIENTENCODING="UTF8")
    versions = {}
    for tool in ("psql","pg_dump","pg_restore"):
        versions[tool] = execute([tool,"--version"], env)
        require(re.search(r"\(PostgreSQL\) 18(?:\.|\s|$)", versions[tool]), "Use PostgreSQL 18 tools")
    folder = Path(tempfile.mkdtemp(prefix="ch061-",dir=parent)).resolve()
    print(folder, flush=True)
    archive = folder / "probe.dump"
    require(sql(env,"target",target,"SELECT 1",True) == "1\n1", "Wrong target")
    mark = secrets.token_hex(8)
    before = [[1,"before-"+mark],[2,"verified-"+mark]]
    start = datetime.now(timezone.utc).isoformat()
    sql(env,"source",source,f"""CREATE SCHEMA ch061;
        CREATE TABLE ch061.probe(id integer PRIMARY KEY,note text NOT NULL);
        INSERT INTO ch061.probe VALUES (1,'before-{mark}'),(2,'verified-{mark}')""",True)
    verify(env,"source",source,before)
    dump_start = monotonic_ns()
    execute(["pg_dump","-w","-d","service=ch061_source","-Fc","--schema=ch061",
             "--file",str(archive)],env)
    dump_end = monotonic_ns()
    fingerprint = digest(archive)
    toc = execute(["pg_restore","--list",str(archive)],env)
    require("TABLE DATA ch061 probe " in toc, "Missing probe data in archive listing")
    (folder / "toc.txt").write_text(toc+"\n", encoding="utf-8")
    sql(env,"source",source,f"INSERT INTO ch061.probe VALUES (3,'after-{mark}')")
    verify(env,"source",source,before+[[3,"after-"+mark]])
    require(sql(env,"target",target,"SELECT 1",True) == "1\n1", "Target collision")
    require(digest(archive) == fingerprint, "Archive changed")
    restore_start = monotonic_ns()
    execute(["pg_restore","-w","--exit-on-error","--single-transaction","--no-owner",
             "--no-privileges","-d","service=ch061_target",str(archive)],env)
    restore_end = monotonic_ns()
    verify(env,"target",target,before)
    end = monotonic_ns()
    record = dict(start_utc=start, end_utc=datetime.now(timezone.utc).isoformat(),
        source=source,target=target,versions=versions,sha256=fingerprint,marker=mark,
        dump_ns=dump_end-dump_start,restore_ns=restore_end-restore_start,
        validation_ns=end-restore_end,source_ids=[1,2,3],restored_ids=[1,2],
        service_rto="pending",recovery_point_gap="pending",physical_pitr="pending")
    (folder / "verified.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--target-id", required=True)
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--reserved-disposable-lab", action="store_true", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    drill(args.source_id,args.target_id,args.private_dir)
