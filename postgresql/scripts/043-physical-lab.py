"""Verify a plain full backup of the disposable Chapter 004 primary only."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs/sql/043-preflight.sql"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def preflight(row, free):
    require(re.fullmatch(r"[1-9][0-9]*", row["system_id"]), "Missing cluster identity")
    require(row["wal_level"] in ("replica", "logical") and row["full_page_writes"] == "on"
            and row["role_ready"] is True, "Unexpected replication settings")
    require(row["free_senders_estimate"] >= 2 and row["active_backups"] == 0,
            "Reserve two senders and run one backup at a time")
    require(row["slots"] == 0 and row["extra_tablespaces"] == 0,
            "Expected the Chapter 004 layout without slots or external tablespaces")
    require(row["database_bytes"] > 0 and free >= 2 * row["database_bytes"] + 2**30,
            "Insufficient estimated space for this small lab")


def lsn(value):
    require(re.fullmatch(r"[0-9A-F]{1,8}/[0-9A-F]{1,8}", value), "Invalid LSN")
    high, low = value.split("/")
    return (int(high, 16) << 32) + int(low, 16)


def summarize(raw, system_id):
    manifest = json.loads(raw)
    require(manifest["PostgreSQL-Backup-Manifest-Version"] == 2
            and str(manifest["System-Identifier"]) == system_id, "Wrong manifest or cluster")
    ranges = manifest["WAL-Ranges"]
    require(isinstance(ranges, list) and ranges, "No WAL ranges")
    for item in ranges:
        require(type(item["Timeline"]) is int and item["Timeline"] > 0
                and lsn(item["Start-LSN"]) < lsn(item["End-LSN"]), "Invalid WAL range")
    return {"manifest_sha256": hashlib.sha256(raw).hexdigest(), "wal_ranges": ranges}


def drill(root):
    H["guard"](root)
    for tool in ("psql", "pg_basebackup", "pg_verifybackup", "pg_waldump"):
        H["check_client"](root, tool)
    start = H["admin_start"](root)
    folder = Path(tempfile.mkdtemp(prefix="evidence-043-", dir=root))
    print(folder, flush=True)
    dest = folder / "base"
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "chapter043"
    evidence = {"primary_start": start, "steps": {}, "recovery": "pending"}

    def save(name, data):
        H["private_write"](folder / name, data)

    def run(name, cmd):
        require(H["admin_start"](root) == start, "Primary changed")
        stamp = datetime.now(timezone.utc).isoformat()
        before = time.monotonic()
        p = subprocess.run(cmd, capture_output=True, cwd=folder, env=env, timeout=900, umask=0o077)
        elapsed = time.monotonic() - before
        save(name + ".stdout", p.stdout)
        save(name + ".stderr", p.stderr)
        require(p.returncode == 0 and not p.stderr.strip(), name + " failed or emitted diagnostics")
        evidence["steps"][name] = {"utc": stamp, "seconds": elapsed, "exit": p.returncode}
        return p.stdout

    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root, "lab_admin")
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}' THEN 1 ELSE 0 END")
    result = run("preflight", H["args_for"](root, "lab_admin") + ["-c", gate, "-f", str(SQL)])
    guard, data = result.splitlines()
    require(guard == b"1", "Wrong source")
    row = json.loads(data)
    preflight(row, shutil.disk_usage(folder).free)
    evidence["system_id"] = row["system_id"]
    dest.mkdir(mode=0o700)
    run("backup", ["pg_basebackup", "-w", "-h", "127.0.0.1", "-p", "55432", "-U", "lab_repl",
                   "-D", str(dest), "-Fp", "-Xs", "--no-slot", "--manifest-checksums=SHA256"])
    manifest = dest / "backup_manifest"
    raw = H["read_owned"](manifest, limit=16 * 2**20)
    evidence.update(summarize(raw, row["system_id"]))
    run("verify", ["pg_verifybackup", str(dest)])
    require(raw == H["read_owned"](manifest, limit=16 * 2**20), "Manifest changed")
    require(H["admin_start"](root) == start, "Primary changed")
    evidence["verified_utc"] = datetime.now(timezone.utc).isoformat()
    save("integrity.json", (json.dumps(evidence, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-disposable-lab", action="store_true", required=True)
    parser.parse_args()
    drill(Path(os.environ["PG_LAB_ROOT"]))
