"""One-shot PostgreSQL 18 slot demonstration on a new private Linux cluster."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

SQL = Path(__file__).resolve().parents[1] / "labs/sql"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def lsn(value):
    check(re.fullmatch(r"[A-F0-9]{1,8}/[A-F0-9]{1,8}", value), "Malformed LSN")
    hi, lo = value.split("/")
    return (int(hi, 16) << 32) + int(lo, 16)


def validate(raw):
    row = json.loads(raw)
    check(re.fullmatch(r"ch047_[0-9a-f]{32}", row["slot"])
          and row["temporary"] is True and row["kind"] == "physical"
          and row["confirmed"] is None, "Unexpected slot identity")
    check(row["rows"] == 2000 and row["reason"] is None
          and row["status"] in ("reserved", "extended"), "Invalid fixture or reservation")
    start, end = lsn(row["initial_insert"]), lsn(row["final_insert"])
    restart = lsn(row["restart"])
    check(lsn(row["initial_restart"]) == restart <= start < end, "Unexpected WAL movement")
    return {"insert_delta_bytes": end-start, "restart_distance_bytes": end-restart}


def drill():
    check(os.geteuid() != 0, "Use a non-root account")
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "LC_ALL": "C",
           "PGCONNECT_TIMEOUT": "3", "PGAPPNAME": "chapter047"}
    for tool in ("initdb", "pg_ctl", "postgres", "psql"):
        version = subprocess.check_output([tool, "--version"], env=env, timeout=5)
        check(re.search(rb"\(PostgreSQL\) 18(?:\.|\s|$)", version), "Expected PostgreSQL 18")
    check(shutil.disk_usage("/tmp").free >= 2**30, "Reserve at least 1 GiB for the lab")
    root = Path(tempfile.mkdtemp(prefix="pg047_", dir="/tmp"))
    print(root, flush=True)
    data = root / "data"

    def run(label, cmd):
        result = subprocess.run(cmd, env=env, cwd=root, capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=90, umask=0o077)
        for suffix, value in (("out", result.stdout), ("err", result.stderr)):
            with (root / f"{label}.{suffix}").open("xb") as handle:
                handle.write(value)
        result.check_returncode()
        return result.stdout.strip()

    run("init", ["initdb", "-D", str(data), "--auth-local=peer", "--auth-host=reject",
                 "--no-locale", "--encoding=UTF8"])
    with (data / "postgresql.conf").open("a") as config:
        config.write(f"""
listen_addresses = ''
unix_socket_directories = '{root}'
unix_socket_permissions = 0700
port = 55447
wal_level = replica
max_replication_slots = 2
max_slot_wal_keep_size = '128MB'
archive_mode = off
""")
    ctl = ["pg_ctl", "-D", str(data), "-w", "-t", "60"]
    client = ["psql", "-X", "-w", "-qAt", "-h", str(root), "-p", "55447",
              "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-v", f"root={root}", "-f"]
    try:
        run("start", ctl + ["-l", str(root/"server.log"), "start"])
        run("before", client + [str(SQL/"047-investigate.sql")])
        metrics = validate(run("slot", client + [str(SQL/"047-create-lab-slot.sql")]))
        for attempt in range(10):
            result = run(f"check-{attempt}", client + [str(SQL/"047-cleanup.sql")])
            if result == b"t":
                break
            check(result == b"f", "Invalid cleanup response")
            time.sleep(0.2)
        check(result == b"t", "Slot or schema still present or endpoint mismatch")
        run("after", client + [str(SQL/"047-investigate.sql")])
    finally:
        if (data / "postmaster.pid").exists():
            run("stop", ctl + ["-m", "fast", "stop"])
    check(not (data / "postmaster.pid").exists(), "Check private cluster shutdown")
    with (root / "verified.json").open("x") as receipt:
        json.dump(metrics, receipt)
    print(metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--new-disposable-cluster", action="store_true", required=True)
    parser.parse_args()
    drill()
