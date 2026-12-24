#!/usr/bin/env python3
"""Guarded, non-persistent Chapter 015 core audit observation."""
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import time

H = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
MAX_DELTA = 1024 * 1024


def log_mark(path):
    st = H["owned"](path, mode=0o600)
    return st.st_dev, st.st_ino, st.st_size


def log_delta(path, mark):
    dev, ino, offset = mark
    st = H["owned"](path, mode=0o600)
    if (st.st_dev, st.st_ino) != (dev, ino) or st.st_size < offset:
        raise ValueError("Log rotated or truncated; repeat with a new observation window")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        opened = os.fstat(f.fileno())
        if (opened.st_dev, opened.st_ino) != (dev, ino) or opened.st_size < offset:
            raise ValueError("Log changed during open")
        f.seek(offset)
        data = f.read(MAX_DELTA + 1)
    after = H["owned"](path, mode=0o600)
    if (after.st_dev, after.st_ino) != (dev, ino) or after.st_size < offset + len(data):
        raise ValueError("Log changed while collecting evidence")
    if len(data) > MAX_DELTA:
        raise ValueError("Log delta exceeds one MiB; stop and review logging volume")
    return data.decode("utf-8", errors="replace").splitlines()


def correlated(lines, token, admin_pid, app_pid):
    # Match the known Chapter 004 text prefix, exact backend PID, actor and
    # random client label. Only the controlled synthetic messages are retained.
    admin = f"[{admin_pid}] {token}-admin lab_admin@ops_lab "
    app = f"[{app_pid}] {token}-denied lab_app@ops_lab "
    expected = [
        (admin, "LOG:", "statement: CREATE TEMP TABLE c015_probe"),
        (admin, "LOG:", "statement: INSERT INTO pg_temp.c015_probe"),
        (admin, "LOG:", "statement: SELECT count(*) FROM pg_temp.c015_probe"),
        (admin, "LOG:", "statement: ROLLBACK;"),
        (app, "ERROR:", "permission denied for table lab_probe"),
    ]
    found = []
    for prefix, severity, marker in expected:
        matches = [line for line in lines if prefix + severity in line and marker in line]
        if not matches:
            return None
        found.append(matches[-1])
    return found


def run_sql(root, start, login, label, sql, expected, deny=False):
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = label
    pred = H["predicate"](root, login, start=start)
    # In the same connection, prove identity and capture PID prior to any probe.
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if login == "lab_admin":
        pred += (" AND current_setting('log_line_prefix')='%m [%p] %a %u@%d '"
                 + " AND current_setting('log_destination')='stderr'"
                 + " AND NOT current_setting('logging_collector')::boolean")
    else:
        pred += (" AND has_table_privilege(current_user,'public.lab_probe','SELECT')"
                 + " AND NOT has_table_privilege(current_user,'public.lab_probe','DELETE')")
    # Division by zero fails closed; -c and -f share one connection and
    # ON_ERROR_STOP prevents dispatch of the probe after a failed guard.
    gate = "SELECT 'guard:' || (pg_backend_pid() / CASE WHEN " + pred + " THEN 1 ELSE 0 END);"
    proc = subprocess.run(H["args_for"](root, login) + ["-c", gate, "-f", "-"], input=sql+"\n",
                          env=env, capture_output=True, text=True, timeout=15)
    lines = proc.stdout.strip().splitlines()
    if not lines or not re.fullmatch(r"guard:[1-9][0-9]*", lines[0]):
        raise ValueError(f"Same-session guard failed for {label}")
    pid = int(lines[0].split(":")[1])
    if deny:
        # ON_ERROR_STOP script status 3 + exact verbose SQLSTATE + relation name.
        if (proc.returncode != 3 or lines[1:] != expected
                or len(re.findall(r"(?m)^.*ERROR:", proc.stderr)) != 1
                or not re.search(r"(?m)ERROR:\s+42501:\s+permission denied for table lab_probe[^\S\n]*$", proc.stderr)):
            raise ValueError("Expected relation permission denial (42501) not established")
    elif proc.returncode or proc.stderr.strip() or lines[1:] != expected:
        raise ValueError(f"Unexpected guarded SQL result for {label}")
    return pid, lines[1:]


def main():
    try:
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, _ = H["guard"](root)
        if H["current_state"](H["read_owned"](hba)) != "original":
            raise ValueError("Restore Chapter 004 HBA first")
        H["check_client"](root)
        start = H["admin_start"](root)
        H["owned"](root / "logs", directory=True, mode=0o700)
        log = root / "logs" / "primary.log"
        mark = log_mark(log)
        token = "c015-" + secrets.token_hex(8)
        evidence = root / ("evidence-" + token)
        evidence.mkdir(mode=0o700)
        H["private_write"](evidence / "window.txt", f"token={token}\nprimary_start={start}\nlog_cursor={mark}\n".encode())
        preflight = """SELECT (current_setting('listen_addresses')='127.0.0.1'
          AND current_setting('log_statement')='none'
          AND current_setting('log_min_messages')='warning'
          AND current_setting('log_min_error_statement')='error'
          AND EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relname='lab_probe' AND c.relkind='r'
            AND c.relowner=(SELECT oid FROM pg_roles WHERE rolname='lab_admin')
            AND NOT c.relrowsecurity)
          AND NOT (SELECT rolsuper FROM pg_roles WHERE rolname='lab_app')
          AND has_table_privilege('lab_app','public.lab_probe','SELECT')
          AND NOT has_table_privilege('lab_app','public.lab_probe','DELETE'))::int;"""
        run_sql(root, start, "lab_admin", token+"-check", preflight, ["1"])
        admin_pid, _ = run_sql(root, start, "lab_admin", token+"-admin", """BEGIN;
SET LOCAL log_parameter_max_length=0;
SET LOCAL log_parameter_max_length_on_error=0;
SET LOCAL log_statement='all';
CREATE TEMP TABLE c015_probe(id integer);
INSERT INTO pg_temp.c015_probe VALUES (1);
SELECT count(*) FROM pg_temp.c015_probe;
ROLLBACK;
SELECT (to_regclass('pg_temp.c015_probe') IS NULL)::int;""", ["1", "1"])
        _, _ = run_sql(root, start, "lab_app", token+"-reader",
                       "SELECT count(*) FROM public.lab_probe WHERE id=1;", ["1"])
        app_pid, _ = run_sql(root, start, "lab_app", token+"-denied",
                             "DELETE FROM public.lab_probe WHERE false;", [], deny=True)
        H["private_write"](evidence / "client-results.txt",
                           f"admin_pid={admin_pid} temporary_count=1 rollback_absent=1\napp_read_count=1\ndenied_pid={app_pid} SQLSTATE=42501\n".encode())
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            selected = correlated(log_delta(log, mark), token, admin_pid, app_pid)
            if selected:
                if H["admin_start"](root) != start:
                    raise ValueError("Primary restarted during evidence window")
                H["private_write"](evidence / "events.txt", ("\n".join(selected)+"\n").encode())
                print(f"Core local evidence observed: {evidence}")
                print("No cluster settings or persistent objects changed. Production gates remain separate.")
                return 0
            time.sleep(0.2)
        raise ValueError("Required new correlated log events were not observed")
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
