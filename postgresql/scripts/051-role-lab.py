"""Rollback-only authorization checks on the reserved Chapter 004 primary."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs/sql/051-provision.sql"
CLEAN = ("to_regnamespace('ch051') IS NULL AND NOT EXISTS "
         "(SELECT FROM pg_roles WHERE left(rolname,6)='ch051_')")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(raw):
    lines = raw.decode().splitlines()
    require(len(lines) == 7 and lines[0] == "matrix-ok"
            and lines[4:] == ["reader-ok", "writer-ok", "rollback-ok"], "Incomplete SQL evidence")
    for line, identity in zip(lines[1:3], ("ch051_reader", "ch051_writer")):
        row = json.loads(line)
        require(row["member"] == identity and row["group"] == identity + "_group"
                and row["inherit"] is True and row["set"] is False and row["admin"] is False,
                "Unexpected membership options")
    defaults = json.loads(lines[3])
    require(defaults["creator"] == "ch051_owner" and defaults["schema"] == "ch051"
            and defaults["kind"] == "r" and defaults["grants"] == [
                ["ch051_reader_group", "SELECT", False, "ch051_owner"],
                *[["ch051_writer_group", op, False, "ch051_owner"]
                  for op in ("DELETE", "INSERT", "SELECT", "UPDATE")]],
            "Unexpected default privileges")


def drill(root):
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    require(H["admin_value"](root, CLEAN, start) == "t", "Existing chapter schema or role")
    folder = Path(tempfile.mkdtemp(prefix="evidence-051-", dir=root))
    print(folder, flush=True)
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "chapter051"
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
         "authorization": "SET LOCAL ROLE", "independent_login": "pending"}, indent=2).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-disposable-lab", required=True, action="store_true")
    parser.parse_args()
    drill(Path(os.environ["PG_LAB_ROOT"]))
