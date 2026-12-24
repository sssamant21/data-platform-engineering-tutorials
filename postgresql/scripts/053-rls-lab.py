"""Rollback-only RLS checks on the reserved Chapter 004 primary."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs/sql/053-provision.sql"
CLEAN = ("to_regnamespace('ch053') IS NULL AND NOT EXISTS "
         "(SELECT FROM pg_roles WHERE left(rolname,6)='ch053_')")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(raw):
    lines = raw.decode().splitlines()
    require(len(lines) == 7 and lines[0] == "tenant_isolation"
            and lines[3:] == ["unmapped-ok", "owner-forced", "seeds-intact", "rollback-ok"],
            "Incomplete RLS evidence")
    for line, login, tenant in zip(lines[1:3], ("ch053_tenant_a", "ch053_tenant_b"), (101, 202)):
        row = json.loads(line)
        require(row["login"] == row["effective"] == login and row["tenant"] == tenant
                and row["active"] is True and type(row["visible"]) is int and row["visible"] == 1,
                "Incorrect identity, RLS state or visible row count")


def drill(root):
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    require(H["admin_value"](root, CLEAN, start) == "t", "Existing chapter schema or role")
    folder = Path(tempfile.mkdtemp(prefix="evidence-053-", dir=root))
    print(folder, flush=True)
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "chapter053"
    cmd = H["args_for"](root, "lab_admin") + [
        "-v", f"root={root}", "-v", f"started={start}", "-f", str(SQL)]
    result = subprocess.run(cmd, env=env, cwd=folder, capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=60)
    save = H["private_write"]
    save(folder / "checks.out", result.stdout)
    save(folder / "checks.err", result.stderr)
    require(result.returncode == 0 and not result.stderr.strip(), "SQL error or diagnostics")
    validate(result.stdout)
    require(H["admin_value"](root, CLEAN, start) == "t", "Rollback not confirmed on fresh connection")
    save(folder / "verified.json", json.dumps({"primary_start": start, "rollback": True,
         "authorization": "SET LOCAL SESSION AUTHORIZATION", "independent_login": "pending", "pool_reuse": "pending"}, indent=2).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-disposable-lab", required=True, action="store_true")
    parser.parse_args()
    drill(Path(os.environ["PG_LAB_ROOT"]))
