"""Generate synthetic events. Server and downstream evidence require separate review."""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs/sql/054-events.sql"
CLEAN = ("to_regnamespace('ch054') IS NULL AND NOT EXISTS "
         "(SELECT FROM pg_roles WHERE rolname='ch054_auditor')")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(raw, tag):
    lines = raw.decode().splitlines()
    require(lines[1:] == ["grant-ok", "revoke-ok", "rollback-ok"], "Incomplete SQL evidence")
    data = json.loads(lines[0])
    require(data["login"] == "lab_admin" and data["database"] == "ops_lab"
            and data["application"] == tag and type(data["pid"]) is int and data["pid"] > 0
            and data["version"].split(".")[0] == "18" and data["at"], "Wrong source")
    names = {row["name"] for row in data["settings"]}
    require({"log_statement", "log_destination", "logging_collector", "log_connections",
             "shared_preload_libraries"} <= names, "Incomplete settings")
    return data["pid"]


def drill(root):
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    require(H["admin_value"](root, CLEAN, start) == "t", "Role or schema collision")
    folder = Path(tempfile.mkdtemp(prefix="evidence-054-", dir=root))
    print(folder, flush=True)
    tag = "chapter054-" + secrets.token_hex(8)
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = tag
    cmd = H["args_for"](root, "lab_admin") + [
        "-v", f"root={root}", "-v", f"started={start}", "-f", str(SQL)]
    result = subprocess.run(cmd, env=env, cwd=folder, capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=45)
    save = H["private_write"]
    save(folder / "checks.out", result.stdout)
    save(folder / "checks.err", result.stderr)
    require(result.returncode == 0 and not result.stderr.strip(), "SQL error or diagnostics")
    pid = validate(result.stdout, tag)
    require(H["admin_value"](root, CLEAN, start) == "t", "Cleanup unconfirmed")
    save(folder / "generation.json", json.dumps(dict(application=tag, pid=pid,
         primary_start=start, rollback=True, server_logs="pending", pgaudit="pending",
         central_delivery="pending", alerts="pending"), indent=2).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-disposable-lab", required=True, action="store_true")
    parser.parse_args()
    drill(Path(os.environ["PG_LAB_ROOT"]))
