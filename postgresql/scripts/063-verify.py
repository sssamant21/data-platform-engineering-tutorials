"""Verify one offline plain-format PostgreSQL 18 lab backup without starting it."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from time import monotonic_ns


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def lsn(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9A-Fa-f]{1,8}/[0-9A-Fa-f]{1,8}", value),
            "Invalid LSN")
    high, low = value.split("/")
    return (int(high, 16) << 32) + int(low, 16)


def validate(m, expected):
    require(m.get("PostgreSQL-Backup-Manifest-Version") == 2, "Expected version 2 manifest")
    require(re.fullmatch(r"[1-9][0-9]{0,19}", expected)
            and str(m.get("System-Identifier")) == expected, "Wrong source ID")
    files = m.get("Files")
    require(isinstance(files, list) and files, "Missing file list")
    for entry in files:
        require(entry.get("Checksum-Algorithm") == "SHA256" and
                re.fullmatch("[0-9a-fA-F]{64}", entry.get("Checksum","")),
                "Expected SHA256 file checksums")
    ranges = m.get("WAL-Ranges")
    require(isinstance(ranges, list) and ranges, "No consistency WAL ranges")
    for item in ranges:
        require(type(item.get("Timeline")) is int and item["Timeline"] > 0 and
                lsn(item.get("Start-LSN")) < lsn(item.get("End-LSN")), "Invalid WAL range")


def run(args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    require(result.returncode == 0 and not result.stderr.strip(),
            "Tool error or diagnostic. Inspect the isolated copy with the same tool privately.")
    return result.stdout.decode("utf-8", errors="replace").strip()


def verify(root, expected, prior=None):
    require(root.is_dir() and root.resolve() == root.absolute() and not root.is_symlink(),
            "Use an offline directory without redirection")
    for name in ("postmaster.pid","standby.signal","recovery.signal","tablespace_map"):
        require(not os.path.lexists(root / name), "Unexpected state file: "+name)
    for name in ("pg_tblspc","pg_wal","backup_manifest","PG_VERSION"):
        path = root / name
        require(path.resolve(strict=True) == path.absolute() and not path.is_symlink(),
                "Redirected path: "+name)
    require(not any((root/"pg_tblspc").iterdir()), "External tablespaces outside lab scope")
    require((root/"PG_VERSION").read_text().strip()=="18", "Wrong server major")
    path = root/"backup_manifest"
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if prior is not None:
        require(digest == prior.lower(), "Manifest differs from protected reference")
    m = json.loads(raw)
    validate(m, expected)
    versions = {}
    for tool in ("pg_verifybackup","pg_waldump"):
        exe = shutil.which(tool)
        require(exe, "Missing "+tool)
        versions[tool] = run([exe,"--version"])
        require(re.search(r"\(PostgreSQL\) 18(?:\.|\s|$)", versions[tool]), "Use version 18 tools")
    start = monotonic_ns()
    output = run([shutil.which("pg_verifybackup"),str(root)])
    require(path.read_bytes()==raw, "Manifest changed during verification")
    return dict(system_id=expected, manifest_sha256=digest, wal_ranges=m["WAL-Ranges"],
                files=len(m["Files"]), elapsed_ns=monotonic_ns()-start, tools=versions,
                verification_output=output, startup="pending", application="pending", pitr="pending")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--source-id", required=True)
    p.add_argument("--expected-sha256")
    args = p.parse_args()
    print(json.dumps(verify(args.directory, args.source_id, args.expected_sha256),indent=2))
